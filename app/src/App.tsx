// 화면 조립: 실전/모의 탭 → 요약 → 기간별 수익 → 투입 단계 → 전략 카드 → 국면 · 전망 → 시장 → 백테스트 → 긴급 중지
import { onAuthStateChanged, signOut, type User } from "firebase/auth";
import { useEffect, useMemo, useState } from "react";
import { isDemo, useCollection, useDoc, useNow, useRecentTrades } from "./data/hooks";
import { BacktestCard } from "./features/backtest/BacktestCard";
import { LoginView } from "./features/auth/LoginView";
import { PauseButton } from "./features/control/PauseButton";
import { PeriodCard } from "./features/home/PeriodCard";
import { SummaryCard } from "./features/home/SummaryCard";
import { OutlookCard } from "./features/insights/OutlookCard";
import { RegimeCard } from "./features/insights/RegimeCard";
import { StageCard } from "./features/insights/StageCard";
import { MarketCard } from "./features/market/MarketCard";
import { StrategyCard } from "./features/strategies/StrategyCard";
import { StrategySheet } from "./features/strategies/StrategySheet";
import { bookOf } from "./lib/calc";
import { auth } from "./lib/firebase";
import { getTheme, setTheme, type ThemePref } from "./lib/theme";
import type { BacktestDoc, BotStatus, MarketDoc, Mode, StrategyDoc, TradeDoc } from "./lib/types";
import { APP_SHA, APP_VERSION } from "./lib/version";
import { Segmented } from "./ui/parts";

// 맨 앞이 메인 전략. 나머지는 비교용 모의 장부
const ORDER = ["combo", "trend4h", "channel", "ma", "breakout"];

function Dashboard({ uid }: { uid: string }) {
  const now = useNow();
  const status = useDoc<BotStatus>("bot/status");
  const strategies = useCollection<StrategyDoc>("strategies");
  const market = useDoc<MarketDoc>("market/now");
  const backtest = useDoc<BacktestDoc>("backtest/latest");
  const trades = useRecentTrades<TradeDoc>(150);
  const [mode, setMode] = useState<Mode>(() => (localStorage.getItem("mode") === "paper" ? "paper" : "live"));
  const [open, setOpen] = useState<string | null>(null);
  const [theme, setThemeState] = useState<ThemePref>(getTheme());

  useEffect(() => { try { localStorage.setItem("mode", mode); } catch { /* 무시 */ } }, [mode]);

  const list = useMemo(
    () => [...(strategies.data ?? [])].sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id)),
    [strategies.data]
  );
  const opened = list.find((s) => s.id === open) ?? null;
  const main = list.find((s) => s.id === ORDER[0]) ?? list[0] ?? null;
  const mainBook = main ? bookOf(main, mode) : null;
  // 모의 탭 요약은 메인 전략만 (비교용 장부까지 더하면 '넣은 돈'이 부풀어 보여요)
  const summaryList = mode === "paper" && main ? [main] : list;
  const error = status.error || strategies.error;

  return (
    <main className="max-w-lg mx-auto px-4 pt-4 space-y-3">
      <header className="flex items-center justify-between px-1">
        <h1 className="text-xl font-extrabold tracking-tight">코인봇{isDemo && <span className="text-c-amber text-sm ml-1.5">미리보기</span>}</h1>
        <div className="flex items-center gap-2">
          <button type="button" aria-label="화면 모드" className="w-9 h-9 rounded-full bg-c-card border border-c-border/60 text-sm"
            onClick={() => { const n = theme === "dark" ? "light" : "dark"; setTheme(n); setThemeState(n); }}>
            {theme === "dark" ? "☀" : "☾"}
          </button>
          {!isDemo && (
            <button type="button" className="text-xs font-semibold text-c-muted px-2" onClick={() => signOut(auth)}>로그아웃</button>
          )}
        </div>
      </header>

      <Segmented value={mode} onChange={setMode} options={[{ key: "live", label: "실전" }, { key: "paper", label: "모의" }]} />

      {error && <div className="p-3.5 rounded-2xl bg-c-up/10 text-c-up text-sm font-medium">{error}</div>}

      <SummaryCard mode={mode} status={status.data} strategies={summaryList} now={now} />
      <PeriodCard list={list} main={main} mode={mode} bt={backtest.data} now={now} />
      <StageCard stage={status.data?.stage} />

      <h2 className="text-[13px] font-bold text-c-muted px-1 pt-2">전략</h2>
      {list.map((s) => <StrategyCard key={s.id} s={s} mode={mode} main={s.id === main?.id} onOpen={() => setOpen(s.id)} />)}

      <h2 className="text-[13px] font-bold text-c-muted px-1 pt-2">투자 참고</h2>
      <RegimeCard ins={backtest.data?.insights} m={market.data} mainName={main?.name ?? "종합"} />
      <OutlookCard ins={backtest.data?.insights} base={mainBook?.equity ?? 1_000_000} mainName={main?.name ?? "종합"} />
      <MarketCard m={market.data} now={now} />
      <BacktestCard bt={backtest.data} now={now} order={ORDER} />
      <PauseButton status={status.data} uid={uid} />

      <footer className="text-center text-[11px] text-c-muted pt-2 pb-4 num">
        앱 {APP_VERSION}{APP_SHA ? ` · ${APP_SHA}` : ""} · 수익을 보장하지 않아요
      </footer>

      {opened && <StrategySheet s={opened} mode={mode} trades={trades.data ?? []} now={now} onClose={() => setOpen(null)} />}
    </main>
  );
}

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(isDemo ? null : undefined);
  useEffect(() => (isDemo ? undefined : onAuthStateChanged(auth, setUser)), []);

  if (isDemo) return <Dashboard uid="demo" />;
  if (user === undefined) return <div className="min-h-screen flex items-center justify-center text-c-muted text-sm">불러오는 중</div>;
  if (!user) return <LoginView />;
  return <Dashboard uid={user.uid} />;
}
