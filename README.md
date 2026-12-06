# 코인봇 🤖

업비트에서 비트코인 현물만 24시간 자동으로 사고파는 봇과, 그 현황을 폰으로 보는 웹앱이에요.
아이폰 홈 화면에 추가해서 앱처럼 써요.

- **봇:** Python 3.12 · Docker · SQLite (서버에서 24시간)
- **앱:** TypeScript · React · Vite · Tailwind CSS · Firebase(로그인, Firestore) · PWA (GitHub Pages)
- **미리보기:** 앱 주소 끝에 `?demo`를 붙이면 Firebase 없이 가짜 데이터로 화면을 볼 수 있어요.

> 수익을 보장하지 않아요. 처음엔 모의(가상 돈)로 돌려 보고, 실전은 잃어도 괜찮은 소액으로만 시작해요.

## 무엇을 하나요

메인 전략은 **종합** 하나예요. 실전에 돈을 넣는다면 종합에만 넣어요. 나머지 네 개는 종합이 왜 그렇게 움직였는지, 다른 방식이면 어땠을지 같이 보려고 **모의로만** 돌려요.
같은 신호를 **모의 장부**(항상 켜짐)와 **실전 장부**(금액을 넣은 전략만)가 같이 따라가요.

| 전략 | 사는 때 | 파는 때 | 역할 |
|---|---|---|---|
| **종합** | 아래 추세 4시간봉 · 돌파 채널이 각각 절반씩. 둘 다 사면 전부, 하나만 사면 절반 | 각 절반이 따로 | 메인 |
| 추세 4시간봉 | 4시간봉 EMA20 > EMA60 · 4시간봉 종가 > EMA60 · **어제 종가 > 100일 평균** | 4시간봉 **종가**가 손절선(최고 종가 − ATR14 × 3) 아래로 끝날 때, 또는 추세가 꺾일 때 | 비교 |
| 돌파 채널 | 가격이 최근 20일 최고가를 넘을 때 | 최근 10일 최저가를 깰 때 | 비교 |
| 50일 평균 | 어제 종가가 50일 평균 위 (하루 한 번) | 아래로 내려가면 | 비교 |
| 변동성 돌파 | 오늘 시가 + 전날 변동폭 × 0.7 (5일 평균 아래면 쉼) | 다음 날 오전 9시 | 비교 |

- 1분봉 9년치(2017~2026)로 검증한 결과는 연구 보고서에 있어요. 종합은 2023년 이후 연 42.6% · 최대 낙폭 -19%였고, 앞으로는 **연 30~50%, 낙폭 -20~-30%** 정도를 현실적인 기대치로 봐요. 2022년 같은 긴 하락장에선 어떤 조합도 플러스가 아니었어요.
- 손절은 4시간봉 **종가**로만, 100일 필터는 **하루 한 번** 판단해요. 장중 꼬리 · 실시간 가격으로 판단하면 성적이 크게 나빠지는 걸 1분봉으로 확인했어요.
- 매일 09:10에 업비트 전체 기간 백테스트를 다시 돌려 앱에 비교표 · 연도별 수익률 · 시장 국면 · 앞으로의 범위로 보여줘요.
- 업비트 계정에 **일일 모으기로 쌓인 BTC가 있어도 봇은 자기 장부가 산 수량까지만 팔아요.**
- 모은 BTC를 개인 지갑으로 옮길 때는 봇 실전 장부가 들고 있는 만큼(앱 → 전략 → 장부의 보유 BTC)은 남겨 두세요. 거래소 BTC가 봇 장부보다 적어지면 봇이 실전 주문을 자동으로 멈춰요.

## 구성

```
업비트 ──시세·주문──▶ 봇 (서버 · Docker) ──쓰기──▶ Firestore ◀──읽기── 앱 (폰)
                        │                                  ▲
                        └──알림·명령──▶ 텔레그램            └── 긴급 중지 요청 (앱이 쓰는 유일한 것)
```

봇 서버는 바깥에서 들어오는 접속을 받지 않아요. 앱과는 Firestore로만 주고받아요.

## 처음 한 번만

1. **Firebase 프로젝트 새로 만들기** (가계부 프로젝트와 따로)
   - Authentication → 이메일/비밀번호 켜기 → 사용자 추가 (내 계정 하나)
   - Firestore Database 만들기 → 규칙에 `firestore.rules` 내용을 붙여넣고 `OWNER_UID`를 내 사용자 UID로 바꾸기
   - 프로젝트 설정 → 서비스 계정 → 새 비공개 키 생성 → 받은 JSON을 서버의 `bot/secrets/firebase_service_account.json`으로
   - 프로젝트 설정 → 내 앱 → 웹 앱 추가 → 설정값을 `app/src/lib/firebaseConfig.ts`에 붙여넣기
2. **업비트 Open API 키** (실전할 때만)
   - 권한은 **자산조회 · 주문조회 · 주문하기**만. **출금하기는 절대 켜지 않아요.**
   - 허용 IP에 서버 IP 하나만 등록해요.
   - Access Key → `bot/secrets/upbit_access_key`, Secret Key → `bot/secrets/upbit_secret_key`
3. **텔레그램 봇 (선택)**: 없어도 돌아가요 (기본 꺼짐). 쓰려면 BotFather로 봇을 만들고 토큰을 `bot/secrets/telegram_bot_token`에. 봇에게 아무 말이나 보낸 뒤 `https://api.telegram.org/bot<토큰>/getUpdates`에서 내 `chat.id`와 `from.id`를 확인해서 `config.yaml`의 `telegram`에 넣고, `docker-compose.yml`의 telegram 줄 `#`를 지워요. 체결 · 자동 중지 알림이 폰으로 오니 실전 전에는 붙이는 걸 권해요.
4. **서버**: 고정 IP가 있는 리눅스 VPS에 Docker를 설치하고 이 레포의 `bot/` 폴더를 올려요.
5. **설정**: `bot/config/config.example.yaml`을 `bot/config/config.yaml`로 복사해요. Firebase 프로젝트 ID(`coinbot-fe104`)는 이미 들어 있어요.
6. **확인 후 시작**
   ```bash
   cd bot
   chmod 600 secrets/*
   docker compose build
   docker compose run --rm bot --check   # 설정 · 비밀값만 검사
   docker compose run --rm bot --backtest # 백테스트만 한 번 (결과 출력, --days 0 을 붙이면 전체 기간)
   docker compose up -d                  # 시작
   docker compose logs -f                # 로그 보기
   ```
7. **앱 배포**: 레포 **Settings → Pages → Build and deployment → Source**를 **GitHub Actions**로. `main`에 올리면 테스트 → 빌드 → 배포가 자동으로 돼요. 폰 사파리에서 열고 공유 → 홈 화면에 추가.

## Windows 노트북에서 Docker 없이 돌리기 (임시)

관리자 권한이 없어 Docker를 못 깔 때 쓰는 방법이에요. 봇은 같고, 실행만 `bot/windows/`의 파일로 해요.

1. [python.org](https://www.python.org/downloads/)에서 Python 3.13을 받아 설치해요. 첫 화면에서 **Add python.exe to PATH** 체크, **Use admin privileges when installing py.exe** 체크 해제 → Install Now
2. GitHub 저장소 **Code → Download ZIP**으로 받아 `C:\coinbot`처럼 **OneDrive 밖** 폴더에 풀어요 (OneDrive가 원장 DB를 동기화하면 파일이 깨질 수 있어요)
3. `bot\secrets\`에 `firebase_service_account.json`을 넣어요
4. `bot\windows\setup.bat` 더블클릭 (처음 한 번: 패키지 설치 + `config.yaml` 만들기)
5. `bot\windows\check.bat` 더블클릭 (설정 검사 + 백테스트 한 번)
6. `bot\windows\run.bat` 더블클릭 → 검은 창이 떠 있는 동안 봇이 돌아요. 멈추면 10초 뒤 자동으로 다시 켜져요. **창을 닫으면 봇이 꺼져요.**

| 파일 | 하는 일 |
|---|---|
| `windows\setup.bat` | 처음 한 번 설치 |
| `windows\check.bat` | 설정 검사 + 백테스트 |
| `windows\run.bat` | 봇 실행 (자동 재시작) |
| `windows\resume.bat` | 실전 주문 중지 풀기 |
| `windows\backtest_all.bat` | 전체 기간(2017년~) 백테스트 + 연도별 수익률 |
| `windows\export_candles.bat` | 전체 기간 1시간봉을 파일로 저장 (전략 연구용) |
| `windows\export_1m.bat` | 전체 기간 1분봉을 연도별 파일로 저장 (1시간 남짓, 이어받기 됨) |

**업데이트 받기 (노트북)**

1. `run.bat` 창을 닫아요
2. 새 ZIP의 파일로 `C:\coinbot`를 덮어써요. `bot\data\`(원장) · `bot\secrets\` · `bot\config\config.yaml`은 ZIP에 없어서 그대로 남아요
3. 설정 키가 바뀐 버전(예: v0.2.9)이면 `bot\config\config.yaml`을 지우고 `setup.bat`을 다시 실행해요 (새 예시로 다시 만들어져요)
4. `run.bat` 다시 실행. 예전 전략 장부는 원장에 남지만 앱 · 알림에선 빠져요
| `windows\bot.bat --옵션` | 그 밖의 명령 (`--check` · `--backtest` · `--resume`) |

노트북이 잠들거나 꺼지면 봇도 멈춰요. 깨어나서 `run.bat` 창이 살아 있으면 이어서 돌아요.

## 실전으로 바꾸기

모의로 최소 4주 돌려서 앱의 **실전 투입 단계** 카드가 다음 단계로 넘어가도 된다고 할 때 해요. 계획: 모의 4주 → 종합에 5만 원으로 3개월 → 3개월마다 최대 2배. 최대 낙폭이 -30%를 넘으면 금액을 절반으로.

1. `config.yaml`에서 `live_enabled: true`
2. 실전으로 돌릴 전략에만 `live_krw`를 넣어요 (예: `combo.live_krw: 50000`, 최소 2만 원). 합계는 `risk.max_total_live_krw`(기본 30만원)를 넘을 수 없어요.
3. 업비트 키 파일 두 개를 `bot/secrets/`에 넣고 `docker-compose.yml`의 upbit 줄 `#`를 지워요
4. 업비트 원화 잔고가 `live_krw` 합계보다 많은지 확인
5. `docker compose up -d --build`로 다시 시작

- `live_krw`를 나중에 늘리거나 줄여도 수익률은 기준가(NAV) 방식이라 틀어지지 않아요. 줄일 땐 장부 현금이 그만큼 있어야 해요.
- 실전을 끄기 전에는 그 전략 장부의 BTC를 먼저 정리해요 (끄면 봇이 그 장부를 더 이상 관리하지 않아요).

## 멈추기 · 다시 켜기

| 방법 | 멈추는 것 | 다시 켜기 |
|---|---|---|
| 앱 **실전 주문 긴급 중지** (두 번 누르기) | 실전 매수 · 매도 (15초 안에) | 서버 `docker compose run --rm bot --resume` 또는 텔레그램 `/resume` |
| 텔레그램 `/pause` | 실전 매수 · 매도 | 위와 같아요 |
| 서버에서 `touch bot/data/KILL` | 실전 매수 · 매도 | 파일 지우고 위와 같이 재개 |
| `docker compose stop` | 봇 전체 | `docker compose start` |

멈춰도 보유 BTC를 자동으로 팔지 않아요. 모의 장부는 계속 돌아요.

## 자주 쓰는 명령

| 위치 | 명령 | 하는 일 |
|---|---|---|
| `bot/` | `pip install -r requirements-dev.txt` | 테스트용 패키지 설치 (처음 한 번) |
| `bot/` | `python -m pytest -q` | 봇 자동 테스트 |
| `bot/` | `docker compose logs -f` | 봇 로그 |
| `app/` | `npm install` | 처음 한 번 (Node.js 22) |
| `app/` | `npm run dev` | 내 컴퓨터에서 미리보기 (`?demo` 붙이면 가짜 데이터) |
| `app/` | `npm test` | 앱 계산 테스트 |
| `app/` | `npm run build` | 배포용 파일 (`app/dist/`) |

## 안전장치

| 장치 | 내용 |
|---|---|
| 출금 권한 없음 | 키가 털려도 출금은 못 해요 (업비트 키 발급 때 사람이 확인) |
| 장부 한도 | 매수는 장부 현금 안에서, 매도는 장부가 산 수량까지만 |
| 실전 금액 상한 | 실전 장부 합계 30만원 (`max_total_live_krw`) |
| 하루 손실 한도 | 실전 장부가 하루 -5%면 자정까지 매수 정지 (손절 매도는 허용) |
| 시간당 주문 수 | 실전 전체 6건 |
| 시세 확인 | 60초 넘게 시세가 안 오거나 실시간 · REST 가격이 1% 넘게 다르면 주문 안 함 |
| 중복 주문 방지 | 주문마다 고유 identifier를 먼저 기록. 응답이 끊기면 새로 주문하지 않고 그 identifier로 조회 |
| 자동 중지 | 주문 API 연속 3회 오류, 업비트 418(차단), 주문 결과 확인 불가, 거래소 BTC < 봇 장부 BTC |
| 데이터 끊김 | 캔들이 없거나 새 날이 시작됐는데 아직 어제 데이터면 '판단 보류' (보유분을 팔지 않음) |

## 버전

앱 맨 아래와 텔레그램 시작 알림에 버전이 보여요. 예) **v0.1.1**

| 자리 | 뜻 |
|---|---|
| 첫째 `0` | 큰 변화 (실전 운영이 안정되면 1로) |
| 둘째 `1` | 기능 묶음 |
| 셋째 `1` | 업데이트 번호. 바꿀 때마다 1씩 올리고 아래 업데이트 내역에 **같은 번호**로 한 줄 |

- 봇 버전(`bot/src/btcbot/__init__.py`, `bot/pyproject.toml`)과 앱 버전(`app/package.json`)은 늘 같은 번호로 맞춰요.
- 셋째 자리는 앞자리를 올려도 0으로 돌아가지 않고 계속 이어져요.

## 업데이트 내역

### v0.2 — 1분봉으로 검증한 전략으로 교체 (2026-12-06)

| 버전 | 날짜 | 내용 |
|---|---|---|
| v0.2.10 | 12/6 | 👆 기간별 수익 카드: 1년 · 6개월 · 3개월을 위에 크게, 1달 · 1주 · 하루는 아래 작게. 칸마다 같은 기간 '사서 보유만' 수익률을 같이 보여주고, **칸을 누르면** 그 기간의 전략 5개 + 보유만을 실제(장부) · 백테스트로 나란히 비교해요. 봇은 장부 기록 시점 시세로 보유만 수익률(`windows.*.holdPct`)을 계산해 올려요 |
| v0.2.9 | 12/6 | 🧪 전략 교체: 메인 **종합**(추세 4시간봉 절반 + 돌파 채널 절반) + 비교용 추세 4시간봉 · 돌파 채널 · 50일 평균 · 변동성 돌파(k 0.7). 그리드 · 1시간봉 추세 추종은 뺐어요. 손절은 4시간봉 종가로만, 100일 필터는 하루 한 번. 봇 코드를 1분봉 2023~2026년에 그대로 돌려 연구 코드와 신호가 100% 같은 걸 확인했어요<br>📱 앱: 종합의 **하루 · 1주 · 1달 · 3개월 · 6개월 · 1년** 수익률과 수익금(같은 기간 백테스트와 나란히), 실전 투입 단계, 시장 국면(상승 · 횡보 · 하락, 최고가 대비, 변동성, 20 · 50 · 100일 평균), 국면별 그 뒤 30일 과거 성적, 앞으로 1달 · 3개월 · 1년 범위(과거 수익률을 섞은 2,000가지), 백테스트 연평균 · 연도별 표<br>⚠️ 예전 `config.yaml`은 `trend` · `grid` 키 때문에 봇이 안 켜져요 → 지우고 `setup.bat` 다시 실행 (아래 "업데이트 받기") |

### v0.1 — 첫 버전 (2026-12-06)

| 버전 | 날짜 | 내용 |
|---|---|---|
| v0.1.8 | 12/6 | ⏱️ 1분봉 내보내기: `--export-candles --unit 1`(Windows는 `windows\export_1m.bat`) → 연도별 파일. 끊겨도 다시 실행하면 이어서 받아요 |
| v0.1.7 | 12/6 | 📦 전략 연구용 캔들 내보내기: `--export-candles`(Windows는 `windows\export_candles.bat`) → `data/candles_KRW-BTC_1h.csv.gz` |
| v0.1.6 | 12/6 | 🐛 추세 추종이 고점 근처에서 손절된 뒤 그 고점을 다시 넘을 때까지 몇 년씩 못 들어가던 문제 (전체 기간 백테스트에서 2019 · 2022 · 2023년 거래 0). 추세가 한 번 꺾였다 살아나면 다시 들어가요 |
| v0.1.5 | 12/6 | 📜 전체 기간 백테스트: `--backtest --days 0`(Windows는 `windows\backtest_all.bat`)으로 업비트에 있는 2017년~ 전체를 돌리고 연도별 수익률 표를 출력. 설정 `backtest.days: 0`이면 앱의 백테스트 카드도 전체 기간 |
| v0.1.4 | 12/6 | 🕘 Windows에서 `No time zone found with key Asia/Seoul`로 봇이 안 켜지던 문제: 시간대 데이터 패키지(`tzdata`) 추가 |
| v0.1.3 | 12/6 | 🪟 Docker 없이 Windows에서 돌리는 실행 파일(`bot/windows/`: setup · check · run · resume), Windows에선 비밀값 파일 권한 경고 끔, Ctrl+C로 깔끔하게 종료 |
| v0.1.2 | 12/6 | ⏯️ 텔레그램 없이도 재개: 서버에서 `docker compose run --rm bot --resume`. 텔레그램 · 업비트 키는 기본 꺼짐(쓸 때 `docker-compose.yml`의 `#` 지우기), 설정 예시에 Firebase 프로젝트 ID |
| v0.1.1 | 12/6 | 🤖 첫 버전: 전략 3개(변동성 돌파 · 추세 추종 · 그리드) 모의 · 실전 장부, 리스크 가드 · 킬스위치, 180일 백테스트, 텔레그램 알림 · 명령, Firestore 연동 앱(실시간 · 구간별 수익률, 수익 곡선, 전략별 지표와 매수 · 매도 기준까지 거리, 매매 내역, 시장 지표, 백테스트 비교, 긴급 중지) |

## 폴더 구조

```
bot/                         🤖 자동매매 봇 (서버)
  src/btcbot/
    strategies/              전략 5개(combo · trend4h · channel · ma · breakout) + 지표 (같은 코드가 백테스트에도 쓰여요)
    execution/               engine.py: 신호 → 주문 금액 · executor.py: 주문 (유일하게 거래소에 주문하는 곳)
    risk/guard.py            한도 · 킬스위치
    ledger/db.py             원장 (SQLite): 장부 · 주문 · 수익 곡선
    upbit/                   업비트 REST · WebSocket · 인증 · 호출 한도
    market/                  시세 상태 · 캔들 캐시 · 바이낸스 공개 시세 · 시장 지표
    backtest/                백테스트
    perf/                    수익률 · 최대 낙폭 · 기간별 수익(metrics.py), 시장 국면 · 전망 범위(regime.py)
    publish/                 Firestore로 보낼 문서 만들기 · 쓰기
    notify/                  텔레그램
    app.py                   조립 (주기 작업들)
  tests/                     자동 테스트 (가짜 업비트로 장애 상황까지)
  config/config.example.yaml 설정 예시
  secrets/                   비밀값 (레포에 안 올림)
app/                         📱 현황 앱 (GitHub Pages)
  src/features/              화면 (home · strategies · insights · market · backtest · control · auth)
  src/data/hooks.ts          Firestore 실시간 구독 · 긴급 중지 요청
  src/data/demo.ts           ?demo 가짜 데이터
  src/lib/                   계산(calc.ts + 테스트) · 표시 형식 · 문서 모양(types.ts)
firestore.rules              Firestore 보안 규칙 (콘솔에 붙여넣기)
CLAUDE.md                    이어서 작업할 때 먼저 읽는 인수인계
```

## Firestore 데이터

봇이 쓰고 앱이 읽어요. 모양은 `bot/src/btcbot/publish/views.py`와 `app/src/lib/types.ts`를 같이 맞춰요.

| 경로 | 내용 | 얼마나 자주 |
|---|---|---|
| `bot/status` | 봇 상태 · 시세 · 실전 중지 여부 · 실전 투입 단계(`stage`) | 30초 |
| `strategies/{id}` | 전략 신호 · 지표 · 매수/매도 기준 · 장부 성과 · 기간별 수익(`windows`: d1~y1 % · 원 · 같은 기간 보유만 %) | 60초 |
| `equity/{id}_{paper\|live}` | 수익 곡선 (최근 48시간 5분 간격 + 120일 1시간 간격) | 5분 |
| `trades/{identifier}` | 체결 한 건 | 체결 때 |
| `market/now` | 24시간 변동 · 김프 · 펀딩비 · RSI · 20/50/100일 평균 | 60초 |
| `backtest/latest` | 백테스트(연평균 · 연도별 · 최근 기간) + 참고 데이터 `insights`(국면 · 변동성 · 전망 범위) | 하루 한 번 |
| `control/state` | 앱 → 봇 긴급 중지 요청 | 봇이 15초마다 읽음 |

하루 쓰기 약 1만 건으로 무료 한도(하루 2만 건)의 절반 정도예요. 앱을 켜 두면 문서가 바뀔 때마다 읽기가 생겨요 (무료 하루 5만 건).

## 알려진 한계

- 앱의 백테스트는 1시간 종가 기준이라 1분봉 연구 결과와 몇 %p 달라요 (종합: 앱 연 52% · 1분봉 연 61%, 전체 기간). 변동성 돌파는 특히 차이가 커요.
- '앞으로의 범위'는 예측이 아니라 과거 수익률을 섞어 본 통계예요. 과거에 없던 일은 들어 있지 않아요.
- 업비트 API 세부(호출 한도, identifier 규칙, 시장가 주문 형식)는 2026년 6월 기준 지식으로 짰어요. 실전 전에 업비트 개발자 문서와 맞춰 봐요 (CLAUDE.md "확인 안 된 것").
- 김프는 테더 원화가를 환율로 써서 실제보다 낮게 나올 수 있어요.
