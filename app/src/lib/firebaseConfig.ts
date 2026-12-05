// Firebase 콘솔 → 프로젝트 설정 → 내 앱(웹)의 설정값을 그대로 붙여넣어요.
// apiKey가 코드에 보이는 것 자체는 정상이에요. 데이터 보호는 Firestore 규칙(firestore.rules)이 담당해요.
// 가계부(keth-buza-gogo)와 섞이지 않게 새 프로젝트를 만들어 쓰는 걸 전제로 해요.
export const firebaseConfig = {
  apiKey: "AIzaSyAd0-GzCnCiOL0_o9Y49ez_FZzAqnnEfxc",
  authDomain: "coinbot-fe104.firebaseapp.com",
  projectId: "coinbot-fe104",
  storageBucket: "coinbot-fe104.firebasestorage.app",
  messagingSenderId: "643478787394",
  appId: "1:643478787394:web:d2e52e6d0b27fcf7fca4db"
};
