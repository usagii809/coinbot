import { signInWithEmailAndPassword } from "firebase/auth";
import { useState } from "react";
import { auth } from "../../lib/firebase";

export function LoginView() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      await signInWithEmailAndPassword(auth, email.trim(), password);
    } catch (err) {
      const code = (err as { code?: string }).code;
      setError(code === "auth/too-many-requests" ? "시도가 너무 많았어요. 잠깐 쉬었다가 다시 해주세요." : "이메일이나 비밀번호가 맞지 않아요.");
    } finally {
      setBusy(false);
    }
  };

  const field = "w-full bg-c-bg text-c-text text-base font-medium rounded-2xl px-4 py-3.5 outline-none focus:ring-2 focus:ring-c-blue transition";
  return (
    <div className="min-h-screen flex items-center justify-center px-4 py-10">
      <div className="w-full max-w-md bg-c-card rounded-3xl p-7 shadow-sm border border-c-border/60">
        <h1 className="text-2xl font-bold">코인봇</h1>
        <p className="text-sm text-c-sub mt-1.5 mb-6">로그인하면 봇의 매매 현황이 실시간으로 보여요.</p>
        <form onSubmit={submit} className="space-y-4">
          <input type="email" required autoComplete="username" placeholder="이메일" aria-label="이메일"
            value={email} onChange={(e) => setEmail(e.target.value)} className={field} />
          <input type="password" required autoComplete="current-password" placeholder="비밀번호" aria-label="비밀번호"
            value={password} onChange={(e) => setPassword(e.target.value)} className={field} />
          {error && <div className="p-3.5 rounded-2xl bg-c-up/10 text-c-up text-sm font-medium">{error}</div>}
          <button type="submit" disabled={busy}
            className="w-full py-3.5 rounded-2xl bg-c-blue text-white text-base font-bold active:scale-[0.99] transition disabled:opacity-60">
            {busy ? "로그인 중..." : "로그인"}
          </button>
        </form>
      </div>
    </div>
  );
}
