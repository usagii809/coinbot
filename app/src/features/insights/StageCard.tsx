// 실전 투입 단계: 모의 4주 → 실전 5만 원 3개월 → 3개월마다 최대 2배
import type { Stage } from "../../lib/types";
import { Card } from "../../ui/parts";

const STEPS = ["모의 운영", "소액 실전", "단계적으로 늘리기"];

export function StageCard({ stage }: { stage: Stage | undefined }) {
  if (!stage) return null;
  const paperDone = stage.paperDays >= stage.paperTargetDays;
  const liveDone = stage.liveDays >= stage.liveTargetDays;
  const prog = stage.step === 1 ? stage.paperDays / stage.paperTargetDays : stage.step === 2 ? stage.liveDays / stage.liveTargetDays : 1;
  const next =
    stage.step === 1
      ? paperDone && stage.autoHalts28d === 0
        ? "모의 4주를 채웠어요. 원하면 config.yaml에서 종합 전략 live_krw를 50,000으로 넣고 live_enabled를 켜요."
        : `모의로 ${Math.max(0, stage.paperTargetDays - stage.paperDays)}일 더 지켜봐요. 그동안 자동 중지가 없어야 다음 단계로 가요.`
      : stage.step === 2
        ? liveDone
          ? "소액 실전 3개월을 채웠어요. 최대 낙폭이 -30%를 넘지 않았다면 금액을 2배까지 늘려도 돼요."
          : `실전 ${Math.max(0, stage.liveTargetDays - stage.liveDays)}일 더. 금액은 그대로 두는 게 계획이에요.`
        : "3개월마다 최대 2배까지만 늘려요. 최대 낙폭이 -30%를 넘으면 금액을 절반으로 줄여요.";
  return (
    <Card>
      <div className="flex items-center justify-between">
        <span className="text-sm font-bold">실전 투입 단계</span>
        <span className="text-[11px] text-c-muted">{stage.step} / 3</span>
      </div>
      <div className="flex gap-1 mt-3">
        {STEPS.map((t, i) => (
          <div key={t} className="flex-1 min-w-0">
            <div className="h-1.5 rounded-full bg-c-border overflow-hidden">
              <div className="h-full bg-c-blue rounded-full" style={{ width: `${i + 1 < stage.step ? 100 : i + 1 === stage.step ? Math.min(100, prog * 100) : 0}%` }} />
            </div>
            <div className={`text-[11px] font-semibold mt-1 truncate ${i + 1 === stage.step ? "text-c-text" : "text-c-muted"}`}>{t}</div>
          </div>
        ))}
      </div>
      <div className="grid grid-cols-2 gap-1.5 mt-3 text-[12px]">
        <div className="bg-c-bg rounded-2xl px-3 py-2">
          <div className="text-[11px] font-semibold text-c-muted">모의</div>
          <div className="num font-bold">{stage.paperDays}일 / {stage.paperTargetDays}일</div>
        </div>
        <div className="bg-c-bg rounded-2xl px-3 py-2">
          <div className="text-[11px] font-semibold text-c-muted">최근 4주 자동 중지</div>
          <div className={`num font-bold ${stage.autoHalts28d ? "text-c-up" : ""}`}>{stage.autoHalts28d}번</div>
        </div>
      </div>
      <p className="text-[12px] text-c-sub mt-2 leading-relaxed">{next}</p>
    </Card>
  );
}
