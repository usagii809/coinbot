// Firebase 콘솔 → 프로젝트 설정 → 내 앱(웹)의 설정값을 그대로 붙여넣어요.
// apiKey가 코드에 보이는 것 자체는 정상이에요. 데이터 보호는 Firestore 규칙(firestore.rules)이 담당해요.
// 가계부(keth-buza-gogo)와 섞이지 않게 새 프로젝트를 만들어 쓰는 걸 전제로 해요.
export const firebaseConfig = {
  apiKey: "여기에-apiKey",
  authDomain: "coinbot-xxxxx.firebaseapp.com",
  projectId: "coinbot-xxxxx",
  storageBucket: "coinbot-xxxxx.firebasestorage.app",
  messagingSenderId: "000000000000",
  appId: "1:000000000000:web:0000000000000000"
};
