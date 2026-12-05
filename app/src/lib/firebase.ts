import { initializeApp } from "firebase/app";
import { browserLocalPersistence, getAuth, setPersistence } from "firebase/auth";
import { getFirestore } from "firebase/firestore";
import { firebaseConfig } from "./firebaseConfig";

export const app = initializeApp(firebaseConfig);
export const auth = getAuth(app);
// 봇 현황은 늘 최신이어야 해서 오프라인 저장소는 쓰지 않아요 (끊기면 '연결 끊김'으로 보여줘요)
export const db = getFirestore(app);

// 아이폰 홈 화면 앱을 다시 열어도 로그인 유지
setPersistence(auth, browserLocalPersistence).catch((err) => console.warn("인증 지속성 설정 참고:", err));
