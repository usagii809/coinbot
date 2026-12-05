// ?demo 일 때 쓰는 가짜 데이터. 실제 봇 문서와 같은 모양이에요 (lib/types.ts).
// 숫자는 화면 확인용으로 지어낸 값이에요.
import type { BacktestDoc, BookView, BotStatus, EquityDoc, MarketDoc, StrategyDoc, TradeDoc } from "../lib/types";

const ts = (ms: number) => ({ toMillis: () => ms, toDate: () => new Date(ms) }) as unknown as BotStatus["updatedAt"];
const PRICE = 132_450_000;

function wave(n: number, seed: number, drift: number, vol: number): number[] {
  const out: number[] = [];
  let v = 1;
  for (let i = 0; i < n; i++) {
    v *= 1 + drift + vol * Math.sin(i * 0.37 + seed) * Math.cos(i * 0.11 + seed * 2);
    out.push(Number(v.toFixed(5)));
  }
  return out;
}

function series(hours: number, stepMin: number, seed: number, drift: number, vol: number, alloc: number) {
  const n = Math.floor((hours * 60) / stepMin);
  const now = Date.now();
  const nav = wave(n, seed, drift, vol);
  return {
    t: nav.map((_, i) => new Date(now - (n - 1 - i) * stepMin * 60_000).toISOString()),
    nav,
    eq: nav.map((v) => Math.round(v * alloc))
  };
}

function book(id: string, mode: "paper" | "live", alloc: number, nav: number, btcAmt: number, r: BookView["returns"], extra: Partial<BookView> = {}): BookView {
  const equity = alloc * nav;
  const btcVal = btcAmt * PRICE;
  return {
    id, mode, allocation: alloc, equity, cash: equity - btcVal, btc: btcAmt, avgCost: btcAmt ? PRICE * 0.985 : null,
    unrealizedPnl: btcAmt ? btcVal * 0.015 : 0, realizedPnl: equity - alloc - (btcAmt ? btcVal * 0.015 : 0), fees: alloc * 0.0021,
    nav, exposurePct: (btcVal / equity) * 100, returns: r, mddPct: -6.4, trades: 38, sells: 19, winRatePct: 57.9,
    buyHaltedUntil: null, liveActive: mode === "live", ...extra
  };
}

export function demoDocs(): Record<string, unknown> {
  const now = Date.now();
  const status: BotStatus = {
    version: "0.1.8", updatedAt: ts(now - 8_000), startedAt: ts(now - 3 * 864e5), lastTickAt: ts(now - 4_000),
    liveEnabled: true, hasUpbitKeys: true, halted: false, halt: null, price: PRICE, priceSource: "ws", priceAgeSec: 1.2,
    candlesUpdatedAt: ts(now - 30_000), strategies: ["breakout", "trend", "grid"]
  };
  const breakout: StrategyDoc = {
    id: "breakout", name: "변동성 돌파", description: "오늘 시가 + 전날 변동폭 × k를 넘으면 사고, 다음 날 오전 9시에 팔아요",
    params: { k: 0.5, ma_filter_days: 5, rebalance_min_pct: 2 },
    signal: {
      exposure: 0, state: "대기", reason: "134,120,000원을 넘으면 매수",
      indicators: [
        { key: "open", label: "오늘 시가", value: 131_800_000, unit: "원", hint: "업비트 일봉은 오전 9시에 시작해요" },
        { key: "range", label: "전날 변동폭", value: 4_640_000, unit: "원", hint: "전날 고가 − 저가" },
        { key: "k", label: "k", value: 0.5, unit: "", hint: "변동폭에 곱하는 값" },
        { key: "target", label: "매수 기준", value: 134_120_000, unit: "원", hint: "시가 + 변동폭 × k" },
        { key: "distance", label: "매수 기준까지", value: 1.26, unit: "%", hint: "음수면 이미 넘음" },
        { key: "ma", label: "5일 평균", value: 129_900_000, unit: "원", hint: "시가가 이보다 위여야 진입" },
        { key: "filter", label: "하락장 필터", value: "통과", unit: "", hint: "" }
      ],
      triggers: [{ label: "매수 기준", side: "buy", price: 134_120_000, distancePct: 1.26 }]
    },
    books: {
      paper: book("breakout:paper", "paper", 1_000_000, 1.0412, 0, { today: 0, w1: 1.8, m1: 4.1, all: 4.12 }),
      live: book("breakout:live", "live", 50_000, 1.0187, 0, { today: 0, w1: 0.9, m1: 1.87, all: 1.87 }, { trades: 6, sells: 3, winRatePct: 66.7 })
    },
    updatedAt: ts(now - 20_000)
  };
  const trend: StrategyDoc = {
    id: "trend", name: "추세 추종", description: "1시간봉 단기 평균이 장기 평균 위로 올라오면 사고, 추적 손절선을 깨면 팔아요",
    params: { ema_fast: 20, ema_slow: 60, atr_period: 14, atr_mult: 3, rebalance_min_pct: 2 },
    signal: {
      exposure: 1, state: "보유", reason: "상승 추세 유지 중, 129,980,000원 아래로 내려가면 매도",
      indicators: [
        { key: "ema_fast", label: "단기 평균 (EMA20)", value: 131_920_000, unit: "원", hint: "1시간봉" },
        { key: "ema_slow", label: "장기 평균 (EMA60)", value: 130_410_000, unit: "원", hint: "1시간봉" },
        { key: "gap", label: "단기 − 장기", value: 1.16, unit: "%", hint: "양수면 상승 추세" },
        { key: "atr", label: "ATR14", value: 820_000, unit: "원", hint: "1시간 평균 변동폭" },
        { key: "stop", label: "추적 손절선", value: 129_980_000, unit: "원", hint: "보유 중 최고가 − ATR × 3" },
        { key: "to_stop", label: "손절선까지", value: -1.86, unit: "%", hint: "" }
      ],
      triggers: [{ label: "추적 손절선", side: "sell", price: 129_980_000, distancePct: -1.86 }]
    },
    books: {
      paper: book("trend:paper", "paper", 1_000_000, 1.0735, 0.0081, { today: 1.42, w1: 3.2, m1: 7.9, all: 7.35 }),
      live: book("trend:live", "live", 50_000, 1.0521, 0.000397, { today: 1.39, w1: 3.0, m1: 5.21, all: 5.21 }, { trades: 4, sells: 2, winRatePct: 50 })
    },
    updatedAt: ts(now - 20_000)
  };
  const grid: StrategyDoc = {
    id: "grid", name: "그리드", description: "평균 주변 구간을 칸으로 나눠 내려가면 조금씩 사고 올라가면 조금씩 팔아요",
    params: { ma_days: 20, width_pct: 10, levels: 5, break_pct: 3, rebalance_min_pct: 2 },
    signal: {
      exposure: 0.4, state: "보유", reason: "5칸 중 2칸 보유 (비중 40%)",
      indicators: [
        { key: "center", label: "20일 평균", value: 133_100_000, unit: "원", hint: "구간의 가운데" },
        { key: "upper", label: "구간 상단", value: 146_410_000, unit: "원", hint: "이 위에선 보유 0%" },
        { key: "lower", label: "구간 하단", value: 119_790_000, unit: "원", hint: "이 아래에선 보유 100%" },
        { key: "level", label: "지금 칸", value: "2 / 5", unit: "", hint: "아래 칸일수록 많이 보유" },
        { key: "break", label: "정리 기준", value: 116_196_300, unit: "원", hint: "하단보다 3% 더 빠지면 전량 정리" }
      ],
      triggers: [
        { label: "다음 매수 칸", side: "buy", price: 129_370_000, distancePct: -2.33 },
        { label: "다음 매도 칸", side: "sell", price: 136_430_000, distancePct: 3.0 }
      ]
    },
    books: { paper: book("grid:paper", "paper", 1_000_000, 0.9874, 0.003, { today: -0.31, w1: -1.1, m1: -1.3, all: -1.26 }), live: null },
    updatedAt: ts(now - 20_000)
  };
  const market: MarketDoc = {
    price: PRICE, change24hPct: 1.84, high24h: 133_900_000, low24h: 129_700_000, kimpPct: 1.92, usdtKrw: 1452,
    binanceUsd: 89_420, fundingPct: 0.0081, rsi14h: 61.3, updatedAt: ts(now - 25_000)
  };
  const eq = (seed: number, drift: number, alloc: number): EquityDoc => ({
    bookId: "", updatedAt: ts(now - 60_000),
    recent: series(48, 5, seed, drift / 30, 0.0012, alloc),
    hourly: series(24 * 40, 60, seed, drift, 0.004, alloc)
  });
  const bt: BacktestDoc = {
    from: new Date(now - 180 * 864e5).toISOString(), to: new Date(now).toISOString(), ranAt: ts(now - 6 * 3600e3), slippagePct: 0.05,
    note: "1시간 종가 기준 시뮬레이션. 실제보다 늦게 사고팔며, 과거 성적이 앞으로의 수익을 뜻하지 않아요.",
    results: [
      { id: "breakout", name: "변동성 돌파", returnPct: 12.4, mddPct: -9.8, trades: 112, winRatePct: 53.6, feesKrw: 61_000, exposurePct: 21, curve: { t: [], nav: wave(180, 1, 0.0007, 0.006) } },
      { id: "trend", name: "추세 추종", returnPct: 18.9, mddPct: -12.1, trades: 46, winRatePct: 39.1, feesKrw: 25_000, exposurePct: 48, curve: { t: [], nav: wave(180, 2, 0.001, 0.008) } },
      { id: "grid", name: "그리드", returnPct: -3.2, mddPct: -15.7, trades: 88, winRatePct: 61.4, feesKrw: 18_000, exposurePct: 63, curve: { t: [], nav: wave(180, 3, -0.0002, 0.007) } }
    ],
    buyHold: { returnPct: 9.6, mddPct: -24.3, curve: { t: [], nav: wave(180, 4, 0.0005, 0.012) } }
  };
  return {
    "bot/status": status,
    "strategies/breakout": breakout,
    "strategies/trend": trend,
    "strategies/grid": grid,
    "market/now": market,
    "equity/breakout_paper": eq(1, 0.0004, 1_000_000),
    "equity/breakout_live": eq(1.3, 0.0003, 50_000),
    "equity/trend_paper": eq(2, 0.0008, 1_000_000),
    "equity/trend_live": eq(2.4, 0.0006, 50_000),
    "equity/grid_paper": eq(3, -0.0001, 1_000_000),
    "backtest/latest": bt
  };
}

export function demoTrades(): TradeDoc[] {
  const now = Date.now();
  const mk = (h: number, strategy: string, mode: "paper" | "live", side: "buy" | "sell", funds: number, pnl: number | null, reason: string): TradeDoc => ({
    identifier: `demo-${h}-${strategy}-${mode}`, strategy, mode, side, volume: funds / PRICE, price: PRICE * (1 - h / 2000), funds,
    fee: funds * 0.0005, pnl, reason, ts: new Date(now - h * 3600e3).toISOString()
  });
  return [
    mk(2, "trend", "live", "buy", 49_900, null, "보유: 상승 추세 진입"),
    mk(2, "trend", "paper", "buy", 1_070_000, null, "보유: 상승 추세 진입"),
    mk(5, "grid", "paper", "buy", 198_000, null, "보유: 5칸 중 2칸 보유 (비중 40%)"),
    mk(15, "breakout", "live", "sell", 51_100, 920, "대기: 새 세션, 어제 진입분 매도"),
    mk(15, "breakout", "paper", "sell", 1_031_000, 18_400, "대기: 새 세션, 어제 진입분 매도"),
    mk(31, "breakout", "live", "buy", 50_000, null, "보유: 돌파 진입"),
    mk(40, "trend", "paper", "sell", 1_052_000, -8_100, "추적 손절선 이탈")
  ];
}
