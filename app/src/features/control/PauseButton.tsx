// 긴급 중지: 두 번 눌러야 보내져요. 봇이 15초 안에 읽고 실전 주문을 멈춰요 (모의는 계속).
// 다시 켜는 건 서버 명령(--resume)이나 텔레그램 /resume으로만 (앱이 털려도 마음대로 재개할 수 없게).
import { useState } from "react";
import { requestPause } from "../../data/hooks";
import type { BotStatus } from "../../lib/types";

export function PauseButton({ status, uid }: { status: BotStatus | null; uid: string }) {
  const [armed, setArmed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  if (!status?.liveEnabled) return null;
  if (status.halted) {
    return <div className="text-center text-xs text-c-muted py-2">실전 주문 중지 상태예요. 재개는 서버 명령(--resume) 또는 텔레그램 /resume</div>;
  }

  const press = async () => {
    if (!armed) { setArmed(true); setTimeout(() => setArmed(false), 4000); return; }
    setBusy(true);
    try {
      await requestPause(uid);
      setMsg("중지 요청을 보냈어요. 15초 안에 반영돼요.");
    } catch (e) {
      setMsg(`보내지 못했어요: ${(e as Error).message}`);
    } finally {
      setBusy(false);
      setArmed(false);
    }
  };

  return (
    <div>
      <button type="button" onClick={press} disabled={busy}
        className={`w-full py-3.5 rounded-2xl text-[15px] font-bold transition active:scale-[0.99] disabled:opacity-60 ${
          armed ? "bg-c-up text-white" : "bg-c-card text-c-up border border-c-up/40"}`}>
        {busy ? "보내는 중..." : armed ? "한 번 더 누르면 실전 주문을 멈춰요" : "실전 주문 긴급 중지"}
      </button>
      {msg && <p className="text-xs text-c-sub text-center mt-2">{msg}</p>}
    </div>
  );
}
