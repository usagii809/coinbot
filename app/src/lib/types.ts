// Firestore 문서 모양. 봇 쪽 `bot/src/btcbot/publish/views.py` · `app.py`와 맞춰요.
import type { Timestamp } from "firebase/firestore";

export type Mode = "paper" | "live";
export type TS = Timestamp | null | undefined;

/** bot/status */
export interface BotStatus {
  version: string;
  updatedAt: TS;
  startedAt: TS;
  lastTickAt: TS;
  liveEnabled: boolean;
  hasUpbitKeys: boolean;
  halted: boolean;
  halt: { reason: string; auto: boolean; source?: string; at: string | null } | null;
  price: number | null;
  priceSource: string;
  priceAgeSec: number | null;
  candlesUpdatedAt: TS;
  strategies: string[];
  stage?: Stage;
}

/** 실전 투입 단계 (모의 4주 → 실전 5만 원 3개월 → 단계적으로 늘리기) */
export interface Stage {
  step: 1 | 2 | 3;
  title: string;
  main: string | null;
  paperDays: number;
  paperTargetDays: number;
  liveDays: number;
  liveTargetDays: number;
  liveKrw: number;
  autoHalts28d: number;
}

export interface Indicator {
  key: string;
  label: string;
  value: number | string | null;
  unit: string;
  hint: string;
}

export interface Trigger {
  label: string;
  side: "buy" | "sell";
  price: number;
  distancePct: number | null;
}

export interface SignalView {
  exposure: number | null;
  state: string;
  reason: string;
  indicators: Indicator[];
  triggers: Trigger[];
}

export interface Returns {
  today: number | null;
  w1: number | null;
  m1: number | null;
  all: number | null;
}

export type WindowKey = "d1" | "w1" | "m1" | "m3" | "m6" | "y1";

/** 최근 기간 수익. full=false면 장부가 그 기간보다 짧아서 since(첫 기록)부터 계산한 값 */
export interface WindowStat {
  pct: number | null;
  krw: number | null;
  full: boolean;
  since: string | null;
  /** 같은 시작 시점부터 BTC를 그냥 들고 있었을 때 (%) */
  holdPct?: number | null;
}

export interface BookView {
  id: string;
  mode: Mode;
  allocation: number;
  equity: number;
  cash: number;
  btc: number;
  avgCost: number | null;
  unrealizedPnl: number;
  realizedPnl: number;
  fees: number;
  nav: number;
  exposurePct: number;
  returns: Returns;
  windows?: Partial<Record<WindowKey, WindowStat>>;
  startedAt?: string | null;
  mddPct: number;
  trades: number;
  sells: number;
  winRatePct: number | null;
  buyHaltedUntil: string | null;
  liveActive: boolean;
}

/** strategies/{id} */
export interface StrategyDoc {
  id: string;
  name: string;
  description: string;
  params: Record<string, number | string | boolean>;
  signal: SignalView | null;
  books: { paper: BookView | null; live: BookView | null };
  updatedAt: TS;
}

export interface Series {
  t: string[];
  nav: number[];
  eq: number[];
}

/** equity/{id}_{mode} */
export interface EquityDoc {
  bookId: string;
  updatedAt: TS;
  recent: Series;
  hourly: Series;
}

/** trades/{identifier} */
export interface TradeDoc {
  identifier: string;
  strategy: string;
  mode: Mode;
  side: "buy" | "sell";
  volume: number;
  price: number | null;
  funds: number;
  fee: number;
  pnl: number | null;
  reason: string | null;
  ts: string;
}

/** market/now */
export interface MarketDoc {
  price: number | null;
  change24hPct: number | null;
  high24h: number | null;
  low24h: number | null;
  kimpPct: number | null;
  usdtKrw: number | null;
  binanceUsd: number | null;
  fundingPct: number | null;
  rsi14h: number | null;
  ma20?: number | null;
  ma50?: number | null;
  ma100?: number | null;
  rsi14d?: number | null;
  updatedAt: TS;
}

export type Recent = Partial<Record<WindowKey, number | null>>;

export interface BacktestResult {
  id: string;
  name: string;
  returnPct: number;
  cagrPct?: number | null;
  yearly?: Record<string, number>;
  recent?: Recent;
  mddPct: number;
  trades: number;
  winRatePct: number | null;
  feesKrw: number;
  exposurePct: number;
  curve: { t: string[]; nav: number[] };
}

/** backtest/latest */
export interface BacktestDoc {
  from: string;
  to: string;
  ranAt: TS;
  slippagePct: number;
  note: string;
  results: BacktestResult[];
  buyHold: {
    returnPct: number | null;
    cagrPct?: number | null;
    mddPct: number;
    yearly?: Record<string, number>;
    recent?: Recent;
    curve: { t: string[]; nav: number[] };
  };
  insights?: Insights;
}

export type Regime = "상승" | "횡보" | "하락";

/** 부트스트랩: 과거 일간 수익률을 30일 덩어리로 섞어 만든 가상의 앞날 2,000개의 분포 (%) */
export interface Range5 {
  p5: number;
  p25: number;
  median: number;
  p75: number;
  p95: number;
  lossProb: number;
}

export interface RegimeStat {
  days: number;
  mean: number | null;
  median: number | null;
  posPct: number | null;
  /** 손실로 끝난 비율. 현금으로 쉬어서 0%인 날은 손실도 이익도 아님 */
  negPct?: number | null;
}

/** backtest/latest.insights — 투자 참고 데이터 (예측이 아니라 과거 통계) */
export interface Insights {
  mainStrategy: string;
  regimeNow: Regime | null;
  regimeDays: number;
  volNow: number | null;
  volPercentile: number | null;
  volMedian: number | null;
  ath: number;
  athDrawdownPct: number;
  daysSinceAth: number;
  forwardByRegime: { strategy: Partial<Record<Regime, RegimeStat>>; hold: Partial<Record<Regime, RegimeStat>> };
  outlook: Record<"m1" | "m3" | "y1", { strategy: Range5; hold: Range5 }>;
}
