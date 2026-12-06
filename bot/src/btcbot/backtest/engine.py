"""백테스트: 실시간과 같은 전략 코드를 과거 1시간봉에 돌려 본다.

방식
- 업비트 1시간봉을 days + 준비 기간(60일)만큼 받아, 매 시간 종가 시점에 전략을 평가한다.
- 일봉은 1시간봉을 KST 09:00 기준으로 묶어 만든다 (진행 중인 오늘 세션 포함).
- 체결은 그 시간 종가 ± 슬리피지, 수수료 0.05%.
- 리밸런스 규칙(최소 주문금액, rebalance_min_pct)은 실시간 엔진과 같다.

한계 (앱에도 표시)
- 1시간 종가로만 판단해서 실제보다 늦게 사고판다. 변동성 돌파는 실제론 돌파 순간에 사지만 여기선 그 시간 종가에 산다.
- 과거 성적이 앞으로의 수익을 뜻하지 않는다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from ..config import UPBIT_FEE_RATE, UPBIT_MIN_ORDER_KRW, AppConfig
from ..market.candles import Candle, MarketData, bar_start, parse_upbit_candles, session_start
from ..perf.regime import block_bootstrap, forward_by_regime, percentile_rank, realized_vol, regime_series
from ..perf.metrics import max_drawdown
from ..strategies import build_strategies
from ..strategies.base import Strategy
from ..upbit.client import UpbitClient

WARMUP_DAYS = 110  # 100일 필터 + 4시간봉 지표 준비 기간


@dataclass
class SimBook:
    cash: float
    btc: float = 0.0
    cost: float = 0.0
    fees: float = 0.0
    trades: int = 0
    sells: int = 0
    wins: int = 0
    exposure_hours: int = 0
    curve: list[tuple[datetime, float]] = field(default_factory=list)

    def equity(self, p: float) -> float:
        return self.cash + self.btc * p


def _rebalance(b: SimBook, exposure: float | None, price: float, min_pct: float, slip: float) -> None:
    if exposure is None:
        return
    eq = b.equity(price)
    cur = b.btc * price
    diff = eq * exposure - cur
    threshold = max(UPBIT_MIN_ORDER_KRW * 1.01, eq * min_pct / 100)
    fee_r = UPBIT_FEE_RATE
    if exposure == 0:
        if b.btc > 0 and cur >= UPBIT_MIN_ORDER_KRW:
            _sell(b, b.btc, price * (1 - slip), fee_r)
        return
    if abs(diff) < threshold:
        return
    if diff > 0:
        krw = min(diff, b.cash / (1 + fee_r))
        if krw >= UPBIT_MIN_ORDER_KRW:
            fill = price * (1 + slip)
            v = krw / fill
            fee = krw * fee_r
            b.cash -= krw + fee
            b.btc += v
            b.cost += krw + fee
            b.fees += fee
            b.trades += 1
    else:
        v = min(-diff / price, b.btc)
        if v * price >= UPBIT_MIN_ORDER_KRW:
            _sell(b, v, price * (1 - slip), fee_r)


def _sell(b: SimBook, v: float, fill: float, fee_r: float) -> None:
    funds = v * fill
    fee = funds * fee_r
    cost_removed = b.cost * v / b.btc if b.btc > 0 else 0.0
    pnl = funds - fee - cost_removed
    b.cash += funds - fee
    b.btc -= v
    b.cost -= cost_removed
    if b.btc < 1e-12:
        b.btc, b.cost = 0.0, 0.0
    b.fees += fee
    b.trades += 1
    b.sells += 1
    b.wins += 1 if pnl > 0 else 0


WINDOWS_H = {"d1": 24, "w1": 24 * 7, "m1": 24 * 30, "m3": 24 * 91, "m6": 24 * 182, "y1": 24 * 365}


def _recent(eq: list[float]) -> dict[str, float | None]:
    """마지막 시점 기준 최근 기간 수익률 (%)."""
    out: dict[str, float | None] = {}
    for k, h in WINDOWS_H.items():
        out[k] = (eq[-1] / eq[-1 - h] - 1) * 100 if len(eq) > h and eq[-1 - h] else None
    return out


def _yearly(curve: list[tuple[datetime, float]]) -> dict[str, float]:
    out: dict[str, float] = {}
    prev = curve[0][1] if curve else None
    last_by_year: dict[int, float] = {}
    for t, v in curve:
        last_by_year[t.year] = v
    for y in sorted(last_by_year):
        if prev:
            out[str(y)] = (last_by_year[y] / prev - 1) * 100
        prev = last_by_year[y]
    return out


def _thin(curve: list[tuple[datetime, float]], max_points: int = 800) -> list[tuple[datetime, float]]:
    """앱에 보낼 곡선은 점이 너무 많지 않게 (Firestore 문서 1MB 한도)."""
    if len(curve) <= max_points:
        return curve
    step = len(curve) / max_points
    picked = [curve[int(i * step)] for i in range(max_points)]
    return picked[:-1] + [curve[-1]]


def _cagr(curve: list[tuple[datetime, float]]) -> float | None:
    if len(curve) < 2:
        return None
    yrs = (curve[-1][0] - curve[0][0]).days / 365.25
    return ((curve[-1][1] / curve[0][1]) ** (1 / yrs) - 1) * 100 if yrs > 0 else None


def run_backtest(cfg: AppConfig, hourly: list[Candle], start: datetime, strategies: list[Strategy] | None = None) -> dict:
    strategies = strategies or build_strategies(cfg)
    slip = cfg.backtest.slippage_pct / 100
    min_pct = {sid: sc.rebalance_min_pct for sid, sc in cfg.strategy_items()}
    books = {s.id: SimBook(cash=1_000_000.0) for s in strategies}
    states: dict[str, dict] = {s.id: {} for s in strategies}
    hourly_eq: dict[str, list[float]] = {s.id: [] for s in strategies}
    bh_first: float | None = None
    bh_curve: list[tuple[datetime, float]] = []
    bh_hourly: list[float] = []
    day_close: list[tuple[datetime, float]] = []  # 국면 통계용 (UTC 0시 = KST 9시 기준 종가)

    daily: list[Candle] = []  # 1시간봉을 받는 대로 일봉 세션에 이어 붙인다 (매번 새로 묶으면 느림)
    bars4h: list[Candle] = []  # 완성된 4시간봉
    cur4: Candle | None = None
    for i, c in enumerate(hourly):
        s0 = session_start(c.ts)
        if daily and daily[-1].ts == s0:
            d = daily[-1]
            daily[-1] = Candle(s0, d.open, max(d.high, c.high), min(d.low, c.low), c.close, d.volume + c.volume)
        else:
            daily.append(Candle(s0, c.open, c.high, c.low, c.close, c.volume))
        b0 = bar_start(c.ts, 4)
        if cur4 is not None and cur4.ts == b0:
            cur4 = Candle(b0, cur4.open, max(cur4.high, c.high), min(cur4.low, c.low), c.close, cur4.volume + c.volume)
        else:
            cur4 = Candle(b0, c.open, c.high, c.low, c.close, c.volume)
        now = c.ts + timedelta(hours=1)  # 이 봉이 막 끝난 시점
        if cur4.ts + timedelta(hours=4) <= now:
            bars4h.append(cur4)
            cur4 = None
        if now < start:
            continue
        md = MarketData(now=now, price=c.close, hourly=hourly[max(0, i - 299) : i + 1], daily=daily[-200:], bars4h=bars4h[-400:])
        for s in strategies:
            sig = s.evaluate(md, states[s.id])
            b = books[s.id]
            _rebalance(b, sig.exposure, c.close, min_pct[s.id], slip)
            if b.btc > 0:
                b.exposure_hours += 1
            e = b.equity(c.close) / 1_000_000.0
            hourly_eq[s.id].append(e)
            if now.hour == 0 or i == len(hourly) - 1:  # 하루 한 점 (UTC 0시 = KST 9시)
                b.curve.append((now, e))
        if bh_first is None:
            bh_first = c.close
        bh_hourly.append(c.close / bh_first)
        if now.hour == 0 or i == len(hourly) - 1:
            bh_curve.append((now, c.close / bh_first))
            day_close.append((now, c.close))

    total_hours = sum(1 for c in hourly if c.ts + timedelta(hours=1) >= start) or 1
    last = hourly[-1].close if hourly else 0.0
    results = []
    names = {s.id: s.name for s in strategies}
    for sid, b in books.items():
        navs = [v for _, v in b.curve]
        results.append(
            {
                "id": sid,
                "name": names[sid],
                "returnPct": (b.equity(last) / 1_000_000.0 - 1) * 100,
                "cagrPct": _cagr(b.curve),
                "mddPct": max_drawdown(navs),
                "trades": b.trades,
                "winRatePct": (b.wins / b.sells * 100) if b.sells else None,
                "feesKrw": b.fees,
                "exposurePct": b.exposure_hours / total_hours * 100,
                "yearly": _yearly(b.curve),
                "recent": _recent(hourly_eq[sid]),
                "curve": {"t": [t.isoformat() for t, _ in _thin(b.curve)], "nav": [round(v, 5) for _, v in _thin(b.curve)]},
            }
        )
    bh_navs = [v for _, v in bh_curve]

    # ---- 참고 데이터: 전망 범위 · 국면별 과거 성적 · 변동성 · 고점 대비
    insights: dict = {}
    closes = [v for _, v in day_close]
    if len(closes) > 130:
        reg = regime_series(closes)
        vols = realized_vol(closes)
        main = next((b for sid, b in books.items() if sid == "combo"), next(iter(books.values())))
        main_navs = [v for _, v in main.curve][: len(closes)]
        main_ret = [main_navs[i] / main_navs[i - 1] - 1 for i in range(1, len(main_navs))]
        bh_ret = [closes[i] / closes[i - 1] - 1 for i in range(1, len(closes))]
        ath = max(closes)
        insights = {
            "mainStrategy": "combo" if "combo" in books else next(iter(books)),
            "regimeNow": reg[-1],
            "regimeDays": next((k for k in range(1, len(reg)) if reg[-1 - k] != reg[-1]), len(reg)),
            "volNow": vols[-1],
            "volPercentile": percentile_rank([v for v in vols if v is not None], vols[-1]) if vols[-1] is not None else None,
            "volMedian": sorted(v for v in vols if v is not None)[len([v for v in vols if v is not None]) // 2],
            "ath": ath,
            "athDrawdownPct": (closes[-1] / ath - 1) * 100,
            "daysSinceAth": len(closes) - 1 - max(i for i, v in enumerate(closes) if v == ath),
            "forwardByRegime": {"strategy": forward_by_regime(reg, main_navs, 30), "hold": forward_by_regime(reg, closes, 30)},
            "outlook": {
                h: {"strategy": block_bootstrap(main_ret, d), "hold": block_bootstrap(bh_ret, d)}
                for h, d in (("m1", 30), ("m3", 91), ("y1", 365))
            },
        }
    return {
        "from": start.isoformat(),
        "to": hourly[-1].ts.isoformat() if hourly else None,
        "slippagePct": cfg.backtest.slippage_pct,
        "note": "1시간 종가 기준 시뮬레이션. 1분봉 연구 결과와 몇 %p 차이가 날 수 있고, 과거 성적이 앞으로의 수익을 뜻하지 않아요.",
        "results": results,
        "buyHold": {
            "returnPct": (bh_navs[-1] - 1) * 100 if bh_navs else None,
            "cagrPct": _cagr(bh_curve),
            "mddPct": max_drawdown(bh_navs),
            "yearly": _yearly(bh_curve),
            "recent": _recent(bh_hourly),
            "curve": {"t": [t.isoformat() for t, _ in _thin(bh_curve)], "nav": [round(v, 5) for _, v in _thin(bh_curve)]},
        },
        "insights": insights,
    }


MAX_PAGES = 600  # 200개 × 600 = 12만 시간 ≈ 13년. 무한 루프 방지용 상한


async def fetch_hourly(upbit: UpbitClient, market: str, days: int, progress=None) -> list[Candle]:
    """1시간봉을 200개씩 거슬러 올라가며 받는다.

    days > 0: 그 기간 + 준비 60일 (180일이면 약 29회 호출)
    days = 0: 업비트에 있는 전체 (KRW-BTC는 2017년 9월부터, 약 450회 호출 · 1~2분)
    """
    need = (days + WARMUP_DAYS) * 24 if days > 0 else MAX_PAGES * 200
    rows: list[dict] = []
    to: str | None = None
    pages = 0
    while len(rows) < need and pages < MAX_PAGES:
        pages += 1
        if progress and pages % 50 == 0:
            progress(pages, len(rows))
        page = await upbit.get_minute_candles(market, unit=60, count=200, to=to)
        if not page:
            break
        rows.extend(page)
        oldest = min(r["candle_date_time_utc"] for r in page)
        to = oldest  # 업비트 'to'는 이 시각 이전(미포함) 캔들
        if len(page) < 200:
            break
    candles = parse_upbit_candles(rows)
    now = datetime.now(timezone.utc)
    return [c for c in candles if c.ts + timedelta(hours=1) <= now]


async def backtest_from_upbit(cfg: AppConfig, upbit: UpbitClient, days: int | None = None, progress=None) -> dict:
    days = cfg.backtest.days if days is None else days
    hourly = await fetch_hourly(upbit, cfg.upbit.market, days, progress=progress)
    if not hourly:
        raise RuntimeError("백테스트용 캔들을 받지 못했습니다")
    if days > 0:
        start = hourly[-1].ts - timedelta(days=days)
    else:
        start = hourly[0].ts + timedelta(days=WARMUP_DAYS)  # 처음 60일은 지표 준비용
    return run_backtest(cfg, hourly, start)
