"""원장 (SQLite).

봇의 모든 상태가 여기에 있다. 프로세스가 죽었다 살아나도 이 파일만 있으면 이어서 동작한다.

장부(book)
- 전략 × 모드(paper/live)마다 하나. id = "breakout:paper" 처럼.
- 현금 · BTC · 보유분 원가 · 실현손익 · 수수료 · 좌수(units)를 들고 있다.
- 수익률은 펀드 기준가(NAV = 평가금 / 좌수) 방식으로 계산한다.
  실전 금액을 중간에 늘리거나 줄여도 수익률이 왜곡되지 않는다 (입출금은 그때 기준가로 좌수를 사고판다).

주문
- 거래소로 보내기 *전에* PENDING으로 먼저 기록한다 (선기록).
- 체결 반영(주문 상태 + 장부 갱신)은 한 트랜잭션으로 처리한다.

숫자
- 원화 · 수량 · 가격은 Decimal 문자열(TEXT)로 저장해 부동소수 오차를 피한다.
- 시각은 모두 UTC ISO 문자열.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..clock import Clock, to_iso

SCHEMA_VERSION = 2

_SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    id           TEXT PRIMARY KEY,
    strategy     TEXT NOT NULL,
    mode         TEXT NOT NULL CHECK (mode IN ('paper','live')),
    allocation   TEXT NOT NULL,
    cash         TEXT NOT NULL,
    btc          TEXT NOT NULL,
    cost         TEXT NOT NULL,
    realized     TEXT NOT NULL,
    fees         TEXT NOT NULL,
    units        TEXT NOT NULL,
    buy_halted_until TEXT,
    created_at   TEXT NOT NULL,
    updated_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    identifier      TEXT PRIMARY KEY,
    book_id         TEXT NOT NULL REFERENCES books(id),
    side            TEXT NOT NULL CHECK (side IN ('bid','ask')),
    krw_amount      TEXT,
    volume          TEXT,
    reason          TEXT,
    status          TEXT NOT NULL CHECK (status IN ('PENDING','SUBMITTED','UNKNOWN','FILLED','FAILED')),
    exchange_uuid   TEXT,
    executed_volume TEXT,
    executed_funds  TEXT,
    paid_fee        TEXT,
    avg_price       TEXT,
    realized_pnl    TEXT,
    error           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_orders_book ON orders(book_id, created_at);
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);

CREATE TABLE IF NOT EXISTS equity_points (
    book_id TEXT NOT NULL,
    ts      TEXT NOT NULL,
    nav     TEXT NOT NULL,
    equity  TEXT NOT NULL,
    price   TEXT NOT NULL,
    PRIMARY KEY (book_id, ts)
);

CREATE TABLE IF NOT EXISTS kv (
    k TEXT PRIMARY KEY,
    v TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    id    INTEGER PRIMARY KEY AUTOINCREMENT,
    ts    TEXT NOT NULL,
    kind  TEXT NOT NULL,
    data  TEXT NOT NULL
);
"""

OPEN_ORDER_STATUSES = ("PENDING", "SUBMITTED", "UNKNOWN")
D0 = Decimal("0")


@dataclass(frozen=True)
class Book:
    id: str
    strategy: str
    mode: str
    allocation: Decimal
    cash: Decimal
    btc: Decimal
    cost: Decimal
    realized: Decimal
    fees: Decimal
    units: Decimal
    buy_halted_until: str | None

    def equity(self, price: float | Decimal) -> Decimal:
        return self.cash + self.btc * Decimal(str(price))

    def nav(self, price: float | Decimal) -> Decimal:
        return self.equity(price) / self.units if self.units > 0 else Decimal("1")

    @property
    def avg_cost(self) -> Decimal | None:
        return self.cost / self.btc if self.btc > 0 else None


@dataclass(frozen=True)
class OrderRow:
    identifier: str
    book_id: str
    side: str
    krw_amount: Decimal | None
    volume: Decimal | None
    reason: str | None
    status: str
    exchange_uuid: str | None
    executed_volume: Decimal | None
    executed_funds: Decimal | None
    paid_fee: Decimal | None
    avg_price: Decimal | None
    realized_pnl: Decimal | None
    error: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class Fill:
    volume: Decimal
    funds: Decimal  # 체결 금액 (수수료 제외)
    fee: Decimal


def _d(v: Any) -> Decimal | None:
    return None if v is None else Decimal(v)


class Ledger:
    def __init__(self, path: Path | str, clock: Clock) -> None:
        self.clock = clock
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(path), isolation_level=None, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=FULL")  # 주문 기록은 유실되면 안 되므로 FULL
        self._conn.execute("PRAGMA foreign_keys=ON")
        self._conn.executescript(_SCHEMA)
        self._conn.execute("INSERT OR IGNORE INTO kv(k, v) VALUES ('schema_version', ?)", (str(SCHEMA_VERSION),))

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def tx(self) -> Iterator[sqlite3.Connection]:
        self._conn.execute("BEGIN IMMEDIATE")
        try:
            yield self._conn
        except BaseException:
            self._conn.execute("ROLLBACK")
            raise
        else:
            self._conn.execute("COMMIT")

    def _now(self) -> str:
        return to_iso(self.clock.now_utc())

    # ------------------------------------------------------------------ kv / events
    def kv_get(self, k: str, default: str | None = None) -> str | None:
        row = self._conn.execute("SELECT v FROM kv WHERE k = ?", (k,)).fetchone()
        return row["v"] if row else default

    def kv_set(self, k: str, v: str) -> None:
        self._conn.execute("INSERT INTO kv(k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v = excluded.v", (k, v))

    def kv_delete(self, k: str) -> None:
        self._conn.execute("DELETE FROM kv WHERE k = ?", (k,))

    def kv_get_json(self, k: str) -> dict[str, Any]:
        raw = self.kv_get(k)
        return json.loads(raw) if raw else {}

    def kv_set_json(self, k: str, v: dict[str, Any]) -> None:
        self.kv_set(k, json.dumps(v, ensure_ascii=False, default=str))

    def count_events(self, kind: str, since: datetime, auto_only: bool = False) -> int:
        rows = self._conn.execute("SELECT data FROM events WHERE kind = ? AND ts >= ?", (kind, to_iso(since))).fetchall()
        if not auto_only:
            return len(rows)
        return sum(1 for r in rows if json.loads(r["data"]).get("auto"))

    def event(self, kind: str, **data: Any) -> None:
        self._conn.execute(
            "INSERT INTO events(ts, kind, data) VALUES (?, ?, ?)",
            (self._now(), kind, json.dumps(data, ensure_ascii=False, default=str)),
        )

    # ------------------------------------------------------------------ books
    def ensure_book(self, strategy: str, mode: str, allocation: int, price: float | None) -> Book:
        """장부가 없으면 만들고, 설정 금액이 바뀌었으면 그 차이만큼 입출금한다."""
        bid = f"{strategy}:{mode}"
        alloc = Decimal(allocation)
        now = self._now()
        with self.tx() as c:
            r = c.execute("SELECT * FROM books WHERE id = ?", (bid,)).fetchone()
            if r is None:
                c.execute(
                    """INSERT INTO books(id, strategy, mode, allocation, cash, btc, cost, realized, fees, units, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, '0', '0', '0', '0', ?, ?, ?)""",
                    (bid, strategy, mode, str(alloc), str(alloc), str(alloc), now, now),
                )
            else:
                book = self._book_from(r)
                delta = alloc - book.allocation
                if delta != 0:
                    if book.cash + delta < 0:
                        raise ValueError(
                            f"{bid}: 금액을 {book.allocation}→{alloc}원으로 줄이려면 현금이 부족합니다 (현금 {book.cash}원). 포지션을 정리한 뒤 줄이세요."
                        )
                    if price is None and book.btc > 0:
                        raise ValueError(f"{bid}: 시세 없이 보유 중인 장부의 금액을 바꿀 수 없습니다")
                    nav = book.nav(price) if price is not None else Decimal("1")
                    new_units = book.units + delta / nav
                    c.execute(
                        "UPDATE books SET allocation = ?, cash = ?, units = ?, updated_at = ? WHERE id = ?",
                        (str(alloc), str(book.cash + delta), str(new_units), now, bid),
                    )
                    c.execute(
                        "INSERT INTO events(ts, kind, data) VALUES (?, 'allocation_change', ?)",
                        (now, json.dumps({"book": bid, "from": str(book.allocation), "to": str(alloc), "nav": str(nav)})),
                    )
        b = self.get_book(bid)
        assert b is not None
        return b

    def get_book(self, book_id: str) -> Book | None:
        r = self._conn.execute("SELECT * FROM books WHERE id = ?", (book_id,)).fetchone()
        return self._book_from(r) if r else None

    def books(self) -> list[Book]:
        return [self._book_from(r) for r in self._conn.execute("SELECT * FROM books ORDER BY id")]

    def set_buy_halt(self, book_id: str, until_iso: str | None) -> None:
        self._conn.execute("UPDATE books SET buy_halted_until = ?, updated_at = ? WHERE id = ?", (until_iso, self._now(), book_id))

    @staticmethod
    def _book_from(r: sqlite3.Row) -> Book:
        return Book(
            id=r["id"], strategy=r["strategy"], mode=r["mode"], allocation=Decimal(r["allocation"]),
            cash=Decimal(r["cash"]), btc=Decimal(r["btc"]), cost=Decimal(r["cost"]), realized=Decimal(r["realized"]),
            fees=Decimal(r["fees"]), units=Decimal(r["units"]), buy_halted_until=r["buy_halted_until"],
        )

    # ------------------------------------------------------------------ orders
    def insert_pending_order(
        self, *, identifier: str, book_id: str, side: str, krw_amount: Decimal | None, volume: Decimal | None, reason: str
    ) -> OrderRow:
        now = self._now()
        self._conn.execute(
            """INSERT INTO orders(identifier, book_id, side, krw_amount, volume, reason, status, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, 'PENDING', ?, ?)""",
            (identifier, book_id, side, None if krw_amount is None else str(krw_amount),
             None if volume is None else str(volume), reason, now, now),
        )
        o = self.get_order(identifier)
        assert o is not None
        return o

    def get_order(self, identifier: str) -> OrderRow | None:
        r = self._conn.execute("SELECT * FROM orders WHERE identifier = ?", (identifier,)).fetchone()
        return self._order_from(r) if r else None

    def update_order(self, identifier: str, **fields: Any) -> None:
        allowed = {"status", "exchange_uuid", "error"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"update_order로 바꿀 수 없는 필드: {bad} (체결은 apply_fill)")
        cols = ", ".join(f"{k} = ?" for k in fields)
        self._conn.execute(f"UPDATE orders SET {cols}, updated_at = ? WHERE identifier = ?", (*fields.values(), self._now(), identifier))

    def apply_fill(self, identifier: str, fill: Fill, exchange_uuid: str | None) -> OrderRow:
        """체결을 주문과 장부에 한 트랜잭션으로 반영한다. 이미 FILLED면 아무것도 하지 않는다 (중복 반영 방지)."""
        now = self._now()
        with self.tx() as c:
            o = c.execute("SELECT * FROM orders WHERE identifier = ?", (identifier,)).fetchone()
            if o is None:
                raise KeyError(identifier)
            if o["status"] == "FILLED":
                return self._order_from(o)
            b = self._book_from(c.execute("SELECT * FROM books WHERE id = ?", (o["book_id"],)).fetchone())
            v, f, fee = fill.volume, fill.funds, fill.fee
            pnl: Decimal | None = None
            if o["side"] == "bid":
                cash, btc, cost = b.cash - f - fee, b.btc + v, b.cost + f + fee
            else:
                sell_v = min(v, b.btc)
                cost_removed = (b.cost * sell_v / b.btc) if b.btc > 0 else D0
                pnl = f - fee - cost_removed
                cash, btc, cost = b.cash + f - fee, b.btc - sell_v, b.cost - cost_removed
                if btc <= 0:
                    btc, cost = D0, D0
            realized = b.realized + (pnl or D0)
            c.execute(
                "UPDATE books SET cash = ?, btc = ?, cost = ?, realized = ?, fees = ?, updated_at = ? WHERE id = ?",
                (str(cash), str(btc), str(cost), str(realized), str(b.fees + fee), now, b.id),
            )
            avg = (f / v).quantize(Decimal("1")) if v > 0 else None
            c.execute(
                """UPDATE orders SET status = 'FILLED', exchange_uuid = COALESCE(?, exchange_uuid), executed_volume = ?,
                   executed_funds = ?, paid_fee = ?, avg_price = ?, realized_pnl = ?, error = NULL, updated_at = ?
                   WHERE identifier = ?""",
                (exchange_uuid, str(v), str(f), str(fee), None if avg is None else str(avg),
                 None if pnl is None else str(pnl), now, identifier),
            )
        out = self.get_order(identifier)
        assert out is not None
        return out

    def open_orders(self, book_id: str | None = None) -> list[OrderRow]:
        ph = ",".join("?" * len(OPEN_ORDER_STATUSES))
        if book_id:
            rows = self._conn.execute(f"SELECT * FROM orders WHERE book_id = ? AND status IN ({ph}) ORDER BY created_at", (book_id, *OPEN_ORDER_STATUSES))
        else:
            rows = self._conn.execute(f"SELECT * FROM orders WHERE status IN ({ph}) ORDER BY created_at", OPEN_ORDER_STATUSES)
        return [self._order_from(r) for r in rows]

    def count_live_orders_since(self, since: datetime) -> int:
        q = "SELECT COUNT(*) AS c FROM orders o JOIN books b ON b.id = o.book_id WHERE b.mode = 'live' AND o.created_at >= ?"
        return int(self._conn.execute(q, (to_iso(since),)).fetchone()["c"])

    def filled_orders(self, book_id: str, limit: int = 50) -> list[OrderRow]:
        rows = self._conn.execute(
            "SELECT * FROM orders WHERE book_id = ? AND status = 'FILLED' ORDER BY updated_at DESC LIMIT ?", (book_id, limit)
        )
        return [self._order_from(r) for r in rows]

    def sell_stats(self, book_id: str) -> tuple[int, int]:
        """(매도 체결 수, 그중 이익 난 수)."""
        rows = self._conn.execute(
            "SELECT realized_pnl FROM orders WHERE book_id = ? AND side = 'ask' AND status = 'FILLED'", (book_id,)
        ).fetchall()
        wins = sum(1 for r in rows if r["realized_pnl"] and Decimal(r["realized_pnl"]) > 0)
        return len(rows), wins

    def count_filled(self, book_id: str) -> int:
        return int(self._conn.execute("SELECT COUNT(*) AS c FROM orders WHERE book_id = ? AND status = 'FILLED'", (book_id,)).fetchone()["c"])

    @staticmethod
    def _order_from(r: sqlite3.Row) -> OrderRow:
        return OrderRow(
            identifier=r["identifier"], book_id=r["book_id"], side=r["side"], krw_amount=_d(r["krw_amount"]),
            volume=_d(r["volume"]), reason=r["reason"], status=r["status"], exchange_uuid=r["exchange_uuid"],
            executed_volume=_d(r["executed_volume"]), executed_funds=_d(r["executed_funds"]), paid_fee=_d(r["paid_fee"]),
            avg_price=_d(r["avg_price"]), realized_pnl=_d(r["realized_pnl"]), error=r["error"],
            created_at=r["created_at"], updated_at=r["updated_at"],
        )

    # ------------------------------------------------------------------ equity
    def add_equity_point(self, book_id: str, ts: datetime, nav: Decimal, equity: Decimal, price: float) -> None:
        self._conn.execute(
            "INSERT OR REPLACE INTO equity_points(book_id, ts, nav, equity, price) VALUES (?, ?, ?, ?, ?)",
            (book_id, to_iso(ts), str(nav), str(equity), str(price)),
        )

    def price_points(self, book_id: str) -> list[tuple[datetime, float]]:
        """장부 기록 시점의 BTC 가격 (같은 기간 '사서 보유만'과 비교용)."""
        rows = self._conn.execute("SELECT ts, price FROM equity_points WHERE book_id = ? ORDER BY ts", (book_id,))
        return [(datetime.fromisoformat(r["ts"]), float(r["price"])) for r in rows if r["price"]]

    def equity_points(self, book_id: str, since: datetime | None = None) -> list[tuple[datetime, Decimal, Decimal]]:
        if since is None:
            rows = self._conn.execute("SELECT ts, nav, equity FROM equity_points WHERE book_id = ? ORDER BY ts", (book_id,))
        else:
            rows = self._conn.execute(
                "SELECT ts, nav, equity FROM equity_points WHERE book_id = ? AND ts >= ? ORDER BY ts", (book_id, to_iso(since))
            )
        return [(datetime.fromisoformat(r["ts"]), Decimal(r["nav"]), Decimal(r["equity"])) for r in rows]

    # ------------------------------------------------------------------ backup
    def backup_to(self, dest: Path) -> None:
        dest.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(str(dest))
        try:
            self._conn.backup(target)
        finally:
            target.close()
