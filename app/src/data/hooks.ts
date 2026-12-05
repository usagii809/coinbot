// Firestore 실시간 구독. 앱은 읽기만 하고, 쓰는 건 긴급 중지(control/state) 하나뿐이에요.
// 주소에 ?demo를 붙이면 Firebase 없이 가짜 데이터(demo.ts)로 화면을 띄워요 (설정 전 미리보기 · 화면 점검용).
import { collection, doc, limit, onSnapshot, orderBy, query, serverTimestamp, setDoc } from "firebase/firestore";
import { useEffect, useState } from "react";
import { db } from "../lib/firebase";
import { demoDocs, demoTrades } from "./demo";

export const isDemo = typeof location !== "undefined" && new URLSearchParams(location.search).has("demo");

export interface Live<T> {
  data: T | null;
  loading: boolean;
  error: string | null;
}

export function useDoc<T>(path: string | null): Live<T> {
  const [state, setState] = useState<Live<T>>({ data: null, loading: !!path, error: null });
  useEffect(() => {
    if (!path) { setState({ data: null, loading: false, error: null }); return; }
    if (isDemo) { setState({ data: (demoDocs()[path] as T) ?? null, loading: false, error: null }); return; }
    setState((s) => ({ ...s, loading: true }));
    const [col, ...rest] = path.split("/");
    return onSnapshot(
      doc(db, col, ...rest),
      (snap) => setState({ data: snap.exists() ? (snap.data() as T) : null, loading: false, error: null }),
      (err) => setState({ data: null, loading: false, error: err.code === "permission-denied" ? "읽기 권한이 없어요 (Firestore 규칙 확인)" : err.message })
    );
  }, [path]);
  return state;
}

export function useCollection<T>(name: string): Live<T[]> {
  const [state, setState] = useState<Live<T[]>>({ data: null, loading: true, error: null });
  useEffect(() => {
    if (isDemo) {
      const all = demoDocs();
      setState({ data: Object.entries(all).filter(([k]) => k.startsWith(`${name}/`)).map(([, v]) => v as T), loading: false, error: null });
      return;
    }
    return onSnapshot(
      collection(db, name),
      (snap) => setState({ data: snap.docs.map((d) => d.data() as T), loading: false, error: null }),
      (err) => setState({ data: null, loading: false, error: err.message })
    );
  }, [name]);
  return state;
}

/** 최근 체결 (전체 전략 · 모드). 문서 수를 아끼려고 한 번에 n건만 */
export function useRecentTrades<T>(n = 100): Live<T[]> {
  const [state, setState] = useState<Live<T[]>>({ data: null, loading: true, error: null });
  useEffect(() => {
    if (isDemo) { setState({ data: demoTrades() as T[], loading: false, error: null }); return; }
    const q = query(collection(db, "trades"), orderBy("ts", "desc"), limit(n));
    return onSnapshot(
      q,
      (snap) => setState({ data: snap.docs.map((d) => d.data() as T), loading: false, error: null }),
      (err) => setState({ data: null, loading: false, error: err.message })
    );
  }, [n]);
  return state;
}

/** 긴급 중지 요청. 봇이 15초 안에 읽고 실전 주문을 멈춰요. 재개는 서버 명령(--resume)이나 텔레그램 /resume으로만 */
export async function requestPause(uid: string): Promise<void> {
  if (isDemo) return;
  await setDoc(doc(db, "control", "state"), { pauseRequested: true, requestedAt: serverTimestamp(), by: uid }, { merge: true });
}

/** 1초마다 바뀌는 지금 시각 ('12초 전' 같은 표시용) */
export function useNow(intervalMs = 1000): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), intervalMs);
    return () => clearInterval(id);
  }, [intervalMs]);
  return now;
}
