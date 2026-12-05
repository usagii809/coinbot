# secrets/

여기 있는 파일은 **절대 GitHub에 올리지 않아요** (`.gitignore`로 막혀 있어요).
서버에만 두고, 권한은 `chmod 600 secrets/*`로 나만 읽게 해요.

| 파일 | 내용 | 없어도 되는 경우 |
|---|---|---|
| `upbit_access_key` | 업비트 Open API Access Key 한 줄 | 실전을 안 쓰면 없어도 돼요 |
| `upbit_secret_key` | 업비트 Open API Secret Key 한 줄 | 위와 같아요 |
| `telegram_bot_token` | 텔레그램 봇 토큰 한 줄 | `telegram.enabled: false` |
| `firebase_service_account.json` | Firebase 서비스 계정 키 JSON | `firebase.enabled: false` |

쓰지 않는 파일은 `docker-compose.yml`의 `secrets:` 두 군데에서 그 줄을 지워요.
