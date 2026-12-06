// ?demo 일 때 쓰는 가짜 데이터. 실제 봇 문서와 같은 모양이에요 (lib/types.ts).
// 장부 숫자는 화면 확인용으로 지어낸 값이고, 백테스트(demoBacktest.json)는 실제 봇 백테스트 결과를 줄여 담은 거예요.
import demoBacktest from "./demoBacktest.json";
import type { BacktestDoc, BookView, BotStatus, EquityDoc, MarketDoc, StrategyDoc, TradeDoc } from "../lib/types";

const ts = (ms: number) => ({ toMillis: () => ms, toDate: () => new Date(ms) }) as unknown as BotStatus["updatedAt"];
const PRICE = 61_160_000;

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

function windows(base: number, pcts: [number, number, number, number, number, number], days: number, allPct: number): BookView["windows"] {
  const span = [1, 7, 30, 91, 182, 365];
  const keys = ["d1", "w1", "m1", "m3", "m6", "y1"] as const;
  const since = new Date(Date.now() - days * 864e5).toISOString();
  return Object.fromEntries(keys.map((k, i) => {
    const full = span[i] <= days;
    const p = full ? pcts[i] : allPct;  // 기록이 짧으면 첫 기록부터 = 전체 수익률
    return [k, { pct: p, krw: (base / (1 + p / 100)) * (p / 100), full, since: full ? null : since, holdPct: full ? [0.84, -2.1][i] ?? -4.6 : -4.6 }];
  }));
}

function strat(id: string, name: string, description: string, params: StrategyDoc["params"], signal: StrategyDoc["signal"], navP: number, btcP: number,
  r: [number, number, number, number, number, number], live: BookView | null = null): StrategyDoc {
  const paper = book(`${id}:paper`, "paper", 1_000_000, navP, btcP, { today: r[0], w1: r[1], m1: r[2], all: (navP - 1) * 100 });
  paper.windows = windows(paper.equity, r, 19, (navP - 1) * 100);
  paper.startedAt = new Date(Date.now() - 19 * 864e5).toISOString();
  return { id, name, description, params, signal, books: { paper, live }, updatedAt: ts(Date.now() - 20_000) };
}

export function demoDocs(): Record<string, unknown> {
  const now = Date.now();
  const status: BotStatus = {
    version: "0.2.10", updatedAt: ts(now - 8_000), startedAt: ts(now - 3 * 864e5), lastTickAt: ts(now - 4_000),
    liveEnabled: false, hasUpbitKeys: false, halted: false, halt: null, price: PRICE, priceSource: "ws", priceAgeSec: 1.2,
    candlesUpdatedAt: ts(now - 30_000), strategies: ["combo", "trend4h", "channel", "ma", "breakout"],
    stage: { step: 1, title: "모의 운영", main: "combo", paperDays: 19, paperTargetDays: 28, liveDays: 0, liveTargetDays: 91, liveKrw: 0, autoHalts28d: 0 }
  };
  const combo = strat("combo", "종합", "4시간봉 추세 추종 절반 + 20일 채널 돌파 절반. 둘 다 사면 전부, 하나만 사면 절반 보유해요",
    { "추세_ema_fast": 20, "추세_ema_slow": 60, "추세_atr_mult": 3, "추세_regime_days": 100, "채널_entry_days": 20, "채널_exit_days": 10, rebalance_min_pct: 2 },
    {
      exposure: 0, state: "대기", reason: "추세: 어제 종가가 100일 평균 아래라 쉬는 중 · 채널: 66,400,000원을 넘으면 매수",
      indicators: [
        { key: "추세_regime", label: "추세 · 100일 평균", value: 79_850_000, unit: "원", hint: "어제 종가가 이 위여야 매수 (하루 한 번 판단)" },
        { key: "추세_ema_fast", label: "추세 · 단기 평균 (EMA20)", value: 60_420_000, unit: "원", hint: "4시간봉" },
        { key: "추세_ema_slow", label: "추세 · 장기 평균 (EMA60)", value: 62_180_000, unit: "원", hint: "4시간봉" },
        { key: "채널_hi", label: "채널 · 20일 최고가", value: 66_400_000, unit: "원", hint: "넘으면 매수" },
        { key: "채널_lo", label: "채널 · 10일 최저가", value: 57_900_000, unit: "원", hint: "깨면 매도" }
      ],
      triggers: [
        { label: "채널 · 20일 최고가", side: "buy", price: 66_400_000, distancePct: 8.57 },
        { label: "추세 · 100일 평균", side: "buy", price: 79_850_000, distancePct: 30.6 }
      ]
    }, 0.9968, 0, [0, 0.21, -0.32, -1.2, 5.4, 4.3]);
  const trend4h = strat("trend4h", "추세 4시간봉", "4시간봉 단기 평균이 장기 평균 위이고 어제 종가가 100일 평균 위면 사요. 4시간봉 종가가 손절선 아래로 끝나면 팔아요",
    { ema_fast: 20, ema_slow: 60, atr_period: 14, atr_mult: 3, regime_days: 100, rebalance_min_pct: 2 },
    { exposure: 0, state: "필터로 쉼", reason: "어제 종가가 100일 평균 아래라 쉬는 중", indicators: [
      { key: "regime", label: "100일 평균", value: 79_850_000, unit: "원", hint: "어제 종가 기준" },
      { key: "ema_fast", label: "단기 평균 (EMA20)", value: 60_420_000, unit: "원", hint: "4시간봉" },
      { key: "ema_slow", label: "장기 평균 (EMA60)", value: 62_180_000, unit: "원", hint: "4시간봉" }
    ], triggers: [{ label: "100일 평균", side: "buy", price: 79_850_000, distancePct: 30.6 }] }, 1.0, 0, [0, 0, 0, 2.4, 6.2, 3.5]);
  const channel = strat("channel", "돌파 채널", "20일 최고가를 넘으면 사고, 10일 최저가를 깨면 팔아요",
    { entry_days: 20, exit_days: 10, rebalance_min_pct: 2 },
    { exposure: 0, state: "대기", reason: "66,400,000원을 넘으면 매수", indicators: [
      { key: "hi", label: "20일 최고가", value: 66_400_000, unit: "원", hint: "어제까지" },
      { key: "lo", label: "10일 최저가", value: 57_900_000, unit: "원", hint: "어제까지" }
    ], triggers: [{ label: "20일 최고가", side: "buy", price: 66_400_000, distancePct: 8.57 }] }, 0.9936, 0, [0, 0, -0.64, -4.8, 4.3, 4.2]);
  const ma = strat("ma", "50일 평균", "어제 종가가 50일 평균 위면 보유, 아래면 쉬어요 (하루 한 번)",
    { days: 50, rebalance_min_pct: 2 },
    { exposure: 0, state: "대기", reason: "어제 종가가 50일 평균 아래 (내일 9시에 다시 판단)", indicators: [
      { key: "ma", label: "50일 평균", value: 68_900_000, unit: "원", hint: "어제까지 종가" }
    ], triggers: [{ label: "50일 평균", side: "buy", price: 68_900_000, distancePct: 12.6 }] }, 0.991, 0, [0, 0, -0.9, -3.2, 5.5, -0.3]);
  const breakout = strat("breakout", "변동성 돌파", "오늘 시가 + 전날 변동폭 × 0.7을 넘으면 사고, 다음 날 오전 9시에 팔아요",
    { k: 0.7, ma_filter_days: 5, rebalance_min_pct: 2 },
    { exposure: 0, state: "필터로 쉼", reason: "시가가 5일 평균 아래라 오늘은 진입하지 않아요", indicators: [
      { key: "open", label: "오늘 시가", value: 60_880_000, unit: "원", hint: "오전 9시" },
      { key: "target", label: "매수 기준", value: 63_310_000, unit: "원", hint: "시가 + 변동폭 × k" }
    ], triggers: [] }, 0.9602, 0, [0, 0, -4.0, 2.5, 6.1, 12.5]);
  const market: MarketDoc = {
    price: PRICE, change24hPct: 0.84, high24h: 61_900_000, low24h: 60_310_000, kimpPct: 1.12, usdtKrw: 1452,
    binanceUsd: 41_420, fundingPct: 0.0061, rsi14h: 48.3, ma20: 61_950_000, ma50: 68_900_000, ma100: 79_850_000, rsi14d: 41.2,
    updatedAt: ts(now - 25_000)
  };
  const eq = (seed: number, drift: number, alloc: number): EquityDoc => ({
    bookId: "", updatedAt: ts(now - 60_000),
    recent: series(48, 5, seed, drift / 30, 0.0006, alloc),
    hourly: series(24 * 19, 60, seed, drift, 0.002, alloc)
  });
  const bt = { ...(demoBacktest as unknown as BacktestDoc), ranAt: ts(now - 6 * 3600e3) };
  return {
    "bot/status": status,
    "strategies/combo": combo,
    "strategies/trend4h": trend4h,
    "strategies/channel": channel,
    "strategies/ma": ma,
    "strategies/breakout": breakout,
    "market/now": market,
    "equity/combo_paper": eq(1, -0.00001, 1_000_000),
    "equity/trend4h_paper": eq(2, 0, 1_000_000),
    "equity/channel_paper": eq(3, -0.00002, 1_000_000),
    "equity/ma_paper": eq(4, -0.00003, 1_000_000),
    "equity/breakout_paper": eq(5, -0.0001, 1_000_000),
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
    mk(30, "combo", "paper", "sell", 498_000, -6_100, "대기: 채널 10일 최저가 이탈"),
    mk(30, "channel", "paper", "sell", 996_000, -12_300, "10일 최저가 이탈"),
    mk(55, "breakout", "paper", "sell", 1_004_000, -9_800, "대기: 새 세션, 어제 진입분 매도"),
    mk(79, "breakout", "paper", "buy", 1_000_000, null, "보유: 돌파 진입"),
    mk(260, "combo", "paper", "buy", 500_000, null, "절반 보유: 채널 20일 최고가 돌파"),
    mk(260, "channel", "paper", "buy", 1_000_000, null, "20일 최고가 돌파")
  ];
}
