"""봇 조립과 실행.

한 프로세스 안에서 아래 작업들이 각자 도는 구조다. 하나가 예외로 죽으면 그 작업만 다시 띄운다(supervise).

  시세      WebSocket 수신 · REST 대체 · 캔들 캐시(1분)
  매매      엔진 틱(10초) → 전략 신호 → 장부별 주문
  기록      수익 곡선 점 찍기(5분) · 실전 장부와 거래소 잔고 대사(5분)
  앱 연동   상태(30초) · 전략(60초) · 시장(60초) · 수익 곡선(5분) 올리기 · 긴급 중지 요청 확인(15초)
  일과      백테스트(매일 09:10) · 일일 보고와 원장 백업(매일 21:00)
  명령      텔레그램 /status /pause /resume
"""

from __future__ import annotations

import asyncio
import signal
from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

import structlog

from . import __version__
from .backtest.engine import backtest_from_upbit
from .clock import Clock, to_iso
from .config import AppConfig
from .execution.engine import Engine
from .execution.executor import Executor, book_label
from .ledger.db import Ledger, OrderRow
from .market.data import CandleCache
from .market.feeds import BinancePublic
from .market.snapshot import build_market_snapshot
from .market.state import MarketState
from .notify.base import Button, LogNotifier, Notifier
from .notify.telegram import TelegramNotifier
from .publish.store import DocStore, FirestoreStore, MemoryStore
from .publish.views import equity_doc, strategy_doc, trade_doc
from .risk.guard import RiskGuard
from .secrets import Secrets
from .strategies import build_strategies
from .upbit.client import UpbitClient
from .upbit.ws import TickerFeed

log = structlog.get_logger(__name__)

EQUITY_SAMPLE_SECONDS = 300


def _hhmm(s: str) -> tuple[int, int]:
    h, m = s.split(":")
    return int(h), int(m)


class Bot:
    def __init__(self, cfg: AppConfig, secrets: Secrets, *, clock: Clock | None = None, store: DocStore | None = None,
                 notifier: Notifier | None = None) -> None:
        self.cfg = cfg
        self.secrets = secrets
        self.clock = clock or Clock(cfg.ops.timezone)
        data_dir = cfg.ops.data_dir
        self.data_dir = data_dir
        self.ledger = Ledger(data_dir / "ledger.db", self.clock)
        self.state = MarketState()
        self.upbit = UpbitClient(
            base_url=cfg.upbit.rest_base, access_key=secrets.upbit_access_key, secret_key=secrets.upbit_secret_key,
            timeout=cfg.upbit.timeout_seconds,
        )
        self.has_keys = secrets.has_upbit_keys
        self.binance = BinancePublic(spot_base=cfg.feeds.binance_spot_base, futures_base=cfg.feeds.binance_futures_base, symbol=cfg.feeds.symbol)

        self.telegram: TelegramNotifier | None = None
        if notifier is not None:
            self.notifier: Notifier = notifier
        elif cfg.telegram.enabled and secrets.telegram_bot_token is not None:
            self.telegram = TelegramNotifier(
                token=secrets.telegram_bot_token, chat_id=cfg.telegram.chat_id,
                allowed_user_ids=cfg.telegram.allowed_user_ids, api_base=cfg.telegram.api_base,
            )
            self.notifier = self.telegram
        else:
            self.notifier = LogNotifier()

        if store is not None:
            self.store: DocStore = store
        elif cfg.firebase.enabled and secrets.firebase_credentials_path is not None:
            self.store = FirestoreStore(credentials_path=secrets.firebase_credentials_path, project_id=cfg.firebase.project_id)
        else:
            self.store = MemoryStore()

        self.candles = CandleCache(upbit=self.upbit, market=cfg.upbit.market)
        self.feed = TickerFeed(ws_url=cfg.upbit.ws_url, market=cfg.upbit.market, state=self.state, rest=self.upbit)
        self.guard = RiskGuard(
            cfg=cfg.risk, market=cfg.upbit.market, ledger=self.ledger, state=self.state, clock=self.clock,
            notifier=self.notifier, upbit=self.upbit if self.has_keys else None, kill_file=data_dir / "KILL",
        )
        self.executor = Executor(
            market=cfg.upbit.market, ledger=self.ledger, guard=self.guard, state=self.state, clock=self.clock,
            notifier=self.notifier, upbit=self.upbit if self.has_keys else None, on_fill=self._on_fill,
        )
        self.strategies = build_strategies(cfg)
        self.engine = Engine(
            cfg=cfg, strategies=self.strategies, ledger=self.ledger, executor=self.executor, guard=self.guard,
            state=self.state, candles=self.candles, clock=self.clock,
        )
        self.started_at = self.clock.now_utc()
        self.last_tick_at: datetime | None = None
        self.active_ids = {st.id for st in self.strategies}

    def active_books(self):
        """설정에서 켜진 전략의 장부만 (예전 버전의 전략 장부는 원장에 남아 있어도 앱 · 보고에서 뺀다)."""
        return [b for b in self.ledger.books() if b.strategy in self.active_ids]

    # ------------------------------------------------------------------ 실행
    async def run(self) -> None:
        log.info("bot_starting", version=__version__, live_enabled=self.cfg.live_enabled, has_upbit_keys=self.has_keys,
                 strategies=[s.id for s in self.strategies])
        if self.cfg.live_enabled and not self.has_keys:
            raise RuntimeError("live_enabled인데 업비트 키가 없습니다")

        ws_task = asyncio.create_task(self.feed.run_ws(), name="ws")
        fb_task = asyncio.create_task(self.feed.run_rest_fallback(), name="rest_fallback")
        await self._wait_first_price()
        self.engine.ensure_books()
        await self._sample_equity()  # 새 장부의 첫 점
        await self.executor.reconcile_open_orders()
        await self._cleanup_old_docs()
        await self.notifier.send(
            f"봇 시작 v{__version__} · 실전 {'켜짐' if self.cfg.live_enabled else '꺼짐'}\n"
            + "\n".join(f"- {book_label(b.id)} {b.allocation:,.0f}원" for b in self.active_books())
        )

        tasks = [
            ws_task,
            fb_task,
            self._supervise("candles", lambda: self.candles.run(self.clock)),
            self._supervise("engine", self._engine_loop),
            self._supervise("equity", lambda: self._every(EQUITY_SAMPLE_SECONDS, self._sample_and_publish_equity, align=True)),
            self._supervise("status", lambda: self._every(30, self._publish_status)),
            self._supervise("strategies", lambda: self._every(60, self._publish_strategies)),
            self._supervise("market", lambda: self._every(60, self._publish_market)),
            self._supervise("control", lambda: self._every(15, self._check_control)),
            self._supervise("consistency", lambda: self._every(300, self._check_live_consistency)),
            self._supervise("daily", self._daily_loop),
        ]
        if self.cfg.backtest.enabled:
            tasks.append(self._supervise("backtest", self._backtest_loop))
        if self.telegram is not None:
            self.telegram.on_command = self._on_command
            self.telegram.on_callback = self._on_callback
            tasks.append(self._supervise("telegram", lambda: self.telegram.poll(self._tg_offset, self._set_tg_offset)))  # type: ignore[union-attr]

        stop = asyncio.Event()
        loop = asyncio.get_running_loop()
        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                loop.add_signal_handler(sig, stop.set)
            except NotImplementedError:  # Windows
                pass
        await stop.wait()
        log.info("bot_stopping")
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.upbit.aclose()
        await self.binance.aclose()
        if self.telegram:
            await self.telegram.aclose()
        self.ledger.close()

    async def _wait_first_price(self, timeout: float = 60.0) -> None:
        waited = 0.0
        while self.state.last_price is None and waited < timeout:
            await asyncio.sleep(1)
            waited += 1
        if self.state.last_price is None:
            self.state.update(await self.upbit.get_price(self.cfg.upbit.market), "rest")

    def _supervise(self, name: str, factory: Callable[[], Awaitable[None]]) -> asyncio.Task:
        async def runner() -> None:
            backoff = 1.0
            while True:
                try:
                    await factory()
                    return
                except asyncio.CancelledError:
                    raise
                except Exception as e:  # noqa: BLE001
                    log.exception("task_crashed", task=name, error=str(e), restart_in=backoff)
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 60)

        return asyncio.create_task(runner(), name=name)

    async def _every(self, seconds: float, fn: Callable[[], Awaitable[None]], align: bool = False) -> None:
        while True:
            if align:
                now = self.clock.now_utc().timestamp()
                await asyncio.sleep(seconds - (now % seconds) + 1)
            try:
                await fn()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                log.exception("periodic_failed", fn=fn.__name__, error=str(e))
            if not align:
                await asyncio.sleep(seconds)

    # ------------------------------------------------------------------ 매매
    async def _engine_loop(self) -> None:
        hb = self.data_dir / "heartbeat"
        while True:
            await self.engine.tick()
            self.last_tick_at = self.clock.now_utc()
            hb.write_text(to_iso(self.last_tick_at))
            await asyncio.sleep(self.cfg.ops.tick_seconds)

    async def _on_fill(self, o: OrderRow) -> None:
        await self.store.set(f"trades/{o.identifier}", trade_doc(o))

    # ------------------------------------------------------------------ 기록
    async def _sample_equity(self) -> None:
        price = self.state.last_price
        if price is None:
            return
        ts = self.clock.now_utc().replace(second=0, microsecond=0)
        ts = ts - timedelta(minutes=ts.minute % 5)
        for b in self.active_books():
            self.ledger.add_equity_point(b.id, ts, b.nav(price), b.equity(price), price)

    async def _cleanup_old_docs(self) -> None:
        """예전 버전 전략(그리드 등)의 앱 문서를 지운다. 원장 기록은 그대로 둔다."""
        old = {b.strategy for b in self.ledger.books()} - self.active_ids
        for sid in old:
            await self.store.delete(f"strategies/{sid}")
            for mode in ("paper", "live"):
                await self.store.delete(f"equity/{sid}_{mode}")
            log.info("old_strategy_docs_removed", strategy=sid)

    async def _sample_and_publish_equity(self) -> None:
        await self._sample_equity()
        for b in self.active_books():
            sid, mode = b.id.split(":")
            await self.store.set(f"equity/{sid}_{mode}", equity_doc(self.ledger, b.id, self.clock))

    async def _check_live_consistency(self) -> None:
        """실전 장부들이 들고 있다고 기록한 BTC보다 거래소 BTC가 적으면 (누가 팔거나 출금함) 실전을 멈춘다."""
        live = [b for b in self.ledger.books() if b.mode == "live"]
        if not live or not self.has_keys:
            return
        coin = self.cfg.upbit.market.split("-")[1]
        accounts = await self.upbit.get_accounts()
        total = sum((Decimal(str(a.get("balance", "0"))) + Decimal(str(a.get("locked", "0")))
                     for a in accounts if a.get("currency") == coin), Decimal("0"))
        booked = sum((b.btc for b in live), Decimal("0"))
        if total + Decimal("0.00000010") < booked:
            await self.guard.halt(f"업비트 BTC {total}개 < 봇 실전 장부 {booked}개 (봇 밖에서 팔았거나 출금한 것으로 보임)", auto=True)

    # ------------------------------------------------------------------ 앱 연동
    async def _publish_status(self) -> None:
        info = self.guard.halt_info()
        await self.store.set("bot/status", {
            "version": __version__,
            "updatedAt": self.clock.now_utc(),
            "startedAt": self.started_at,
            "lastTickAt": self.last_tick_at,
            "liveEnabled": self.cfg.live_enabled,
            "hasUpbitKeys": self.has_keys,
            "halted": info is not None,
            "halt": info,
            "price": self.state.last_price,
            "priceSource": self.state.source,
            "priceAgeSec": self.state.age_seconds(),
            "candlesUpdatedAt": self.candles.updated_at,
            "strategies": [s.id for s in self.strategies],
            "stage": self._stage(),
        })

    def _stage(self) -> dict:
        """실전 투입 단계 (보고서의 계획: 모의 4주 → 실전 5만 원 3개월 → 단계적으로 늘리기)."""
        main = "combo" if "combo" in self.active_ids else next(iter(self.active_ids), None)
        paper = self.ledger.get_book(f"{main}:paper") if main else None
        live = self.ledger.get_book(f"{main}:live") if main else None
        pts = self.ledger.equity_points(f"{main}:paper") if paper else []
        live_pts = self.ledger.equity_points(f"{main}:live") if live else []
        now = self.clock.now_utc()
        paper_days = (now - pts[0][0]).days if pts else 0
        live_days = (now - live_pts[0][0]).days if live_pts else 0
        since = now - timedelta(days=28)
        auto_halts = self.ledger.count_events("halt", since, auto_only=True)
        if not (self.cfg.live_enabled and live):
            step, title = 1, "모의 운영"
        elif live_days < 91:
            step, title = 2, "소액 실전"
        else:
            step, title = 3, "단계적으로 늘리기"
        return {"step": step, "title": title, "main": main, "paperDays": paper_days, "paperTargetDays": 28,
                "liveDays": live_days, "liveTargetDays": 91, "liveKrw": float(live.allocation) if live else 0,
                "autoHalts28d": auto_halts}

    async def _publish_strategies(self) -> None:
        price = self.state.last_price
        if price is None:
            return
        for s in self.strategies:
            doc = strategy_doc(self.cfg, s, self.engine.signals.get(s.id), self.ledger, price, self.clock, self.cfg.live_enabled)
            await self.store.set(f"strategies/{s.id}", doc)

    async def _publish_market(self) -> None:
        snap = await build_market_snapshot(upbit=self.upbit, binance=self.binance, candles=self.candles,
                                           market=self.cfg.upbit.market, usdt_market=self.cfg.upbit.usdt_market)
        snap["updatedAt"] = self.clock.now_utc()
        await self.store.set("market/now", snap)

    async def _check_control(self) -> None:
        ctl = await self.store.get("control/state")
        if ctl and ctl.get("pauseRequested"):
            await self.guard.halt("앱에서 긴급 중지", auto=False, source="app")
            await self.store.set("control/state", {"pauseRequested": False, "handledAt": self.clock.now_utc()}, merge=True)
            await self._publish_status()

    # ------------------------------------------------------------------ 일과
    async def _sleep_until(self, hhmm: str) -> None:
        h, m = _hhmm(hhmm)
        now = self.clock.now_local()
        target = now.replace(hour=h, minute=m, second=0, microsecond=0)
        if target <= now:
            target += timedelta(days=1)
        await asyncio.sleep((target - now).total_seconds())

    async def _backtest_loop(self) -> None:
        today = self.clock.now_local().date().isoformat()
        if self.ledger.kv_get("backtest_last") != today:
            await self._run_backtest()
        while True:
            await self._sleep_until(self.cfg.backtest.run_at)
            await self._run_backtest()

    async def _run_backtest(self) -> None:
        log.info("backtest_start", days=self.cfg.backtest.days)
        res = await backtest_from_upbit(self.cfg, self.upbit)
        res["ranAt"] = self.clock.now_utc()
        await self.store.set("backtest/latest", res)  # 참고 데이터(insights)도 이 문서 안에 (Firestore 규칙을 안 바꿔도 되게)
        self.ledger.kv_set("backtest_last", self.clock.now_local().date().isoformat())
        log.info("backtest_done", results=[(r["id"], round(r["returnPct"], 2)) for r in res["results"]])

    async def _daily_loop(self) -> None:
        while True:
            await self._sleep_until(self.cfg.ops.daily_report_time)
            await self.notifier.send(self.status_text(title="[일일 보고]"))
            self._backup()

    def _backup(self) -> None:
        d = self.data_dir / "backups"
        name = f"ledger-{self.clock.now_local():%Y%m%d}.db"
        self.ledger.backup_to(d / name)
        cutoff = self.clock.now_local() - timedelta(days=self.cfg.ops.backup_keep_days)
        for f in d.glob("ledger-*.db"):
            try:
                if datetime.strptime(f.stem.split("-")[1], "%Y%m%d").date() < cutoff.date():
                    f.unlink()
            except (ValueError, IndexError):
                continue
        log.info("ledger_backup", file=name)

    # ------------------------------------------------------------------ 텔레그램
    def _tg_offset(self) -> int:
        return int(self.ledger.kv_get("tg_offset", "0") or 0)

    def _set_tg_offset(self, v: int) -> None:
        self.ledger.kv_set("tg_offset", str(v))

    def status_text(self, title: str = "[상태]") -> str:
        price = self.state.last_price or 0.0
        lines = [f"{title} BTC {price:,.0f}원"]
        reason = self.guard.halt_reason()
        lines.append(f"실전: {'중지 · ' + reason if reason else ('켜짐' if self.cfg.live_enabled else '꺼짐')}")
        for b in self.active_books():
            sig = self.engine.signals.get(b.strategy)
            nav = b.nav(price) if price else Decimal("1")
            lines.append(f"- {book_label(b.id)}: {b.equity(price):,.0f}원 ({(nav - 1) * 100:+.2f}%) · {sig.state if sig else '-'}")
        return "\n".join(lines)

    async def _on_command(self, cmd: str, uid: int) -> str | None:
        if cmd in ("/status", "/start"):
            return self.status_text()
        if cmd == "/pause":
            await self.guard.halt(f"텔레그램 /pause (user {uid})", auto=False, source="telegram")
            await self._publish_status()
            return None
        if cmd == "/resume":
            if not self.guard.halted:
                return "실전 주문은 이미 켜져 있습니다."
            return f"실전 주문을 재개할까요?\n멈춘 이유: {self.guard.halt_reason()}"
        return "명령: /status /pause /resume"

    async def _on_callback(self, data: str, uid: int) -> str | None:
        if data == "resume:confirm":
            if self.guard.kill_file.exists():
                return f"킬 파일({self.guard.kill_file})이 있어 재개할 수 없습니다. 서버에서 지운 뒤 다시 시도하세요."
            self.guard.resume()
            await self.store.set("control/state", {"pauseRequested": False}, merge=True)
            await self._publish_status()
            return "실전 주문을 재개했습니다."
        if data == "resume:cancel":
            return "재개를 취소했습니다."
        return None


def ensure_dirs(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


__all__ = ["Bot", "Button"]
