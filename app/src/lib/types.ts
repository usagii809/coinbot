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
  updatedAt: TS;
}

export interface BacktestResult {
  id: string;
  name: string;
  returnPct: number;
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
  buyHold: { returnPct: number | null; mddPct: number; curve: { t: string[]; nav: number[] } };
}
