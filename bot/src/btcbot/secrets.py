"""비밀값 로딩.

원칙
- 비밀값은 Docker secrets 파일(`/run/secrets/<이름>`)로만 주입한다.
  `.env` 평문이나 이미지에 굽는 방식은 쓰지 않는다.
- 값은 `SecretStr`로 감싸 repr/로그에 원문이 찍히지 않게 한다.
- 개발 편의를 위한 환경변수 경로는 `BTCBOT_ALLOW_ENV_SECRETS=1`일 때만 열리고,
  열리면 경고 로그를 남긴다.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path

import structlog
from pydantic import SecretStr

log = structlog.get_logger(__name__)

DEFAULT_SECRETS_DIR = Path("/run/secrets")


class SecretsError(RuntimeError):
    pass


@dataclass(frozen=True)
class Secrets:
    telegram_bot_token: SecretStr | None
    upbit_access_key: SecretStr | None
    upbit_secret_key: SecretStr | None
    # Firebase 서비스 계정 JSON 파일 경로 (내용은 firebase-admin이 직접 읽는다)
    firebase_credentials_path: Path | None

    @property
    def has_upbit_keys(self) -> bool:
        return self.upbit_access_key is not None and self.upbit_secret_key is not None


def _read_secret(name: str, secrets_dir: Path, *, required: bool) -> SecretStr | None:
    path = secrets_dir / name
    if path.is_file():
        mode = path.stat().st_mode
        # 그룹·기타 사용자에게 읽기 권한이 있으면 경고 (리눅스 서버의 파일 권한 실수 탐지용).
        # Windows는 이 권한 비트를 쓰지 않아서 검사하지 않는다.
        if os.name != "nt" and mode & (stat.S_IRGRP | stat.S_IROTH):
            log.warning("secret_file_permissions_too_open", secret=name, mode=oct(mode & 0o777))
        value = path.read_text(encoding="utf-8").strip()
        if not value:
            raise SecretsError(f"비밀값 파일이 비어 있습니다: {path}")
        return SecretStr(value)

    if os.environ.get("BTCBOT_ALLOW_ENV_SECRETS") == "1":
        env_name = f"BTCBOT_{name.upper()}"
        value = os.environ.get(env_name, "").strip()
        if value:
            log.warning("secret_loaded_from_env", secret=name, hint="개발용입니다. 운영에서는 Docker secrets를 쓰세요")
            return SecretStr(value)

    if required:
        raise SecretsError(f"필수 비밀값이 없습니다: {path}")
    return None


def load_secrets(*, live: bool, telegram: bool, firebase: bool, secrets_dir: Path | None = None) -> Secrets:
    """비밀값을 읽는다. 켜진 기능에 필요한 값이 없으면 기동을 막는다.

    업비트 키는 실전이 아니어도 있으면 읽는다 (잔고 표시용). 실전이면 필수.
    """
    d = Path(os.environ.get("BTCBOT_SECRETS_DIR", secrets_dir or DEFAULT_SECRETS_DIR))
    token = _read_secret("telegram_bot_token", d, required=telegram)
    ak = _read_secret("upbit_access_key", d, required=live)
    sk = _read_secret("upbit_secret_key", d, required=live)
    fb = d / "firebase_service_account.json"
    if firebase and not fb.is_file():
        raise SecretsError(f"Firebase 서비스 계정 파일이 없습니다: {fb}")
    return Secrets(
        telegram_bot_token=token,
        upbit_access_key=ak,
        upbit_secret_key=sk,
        firebase_credentials_path=fb if fb.is_file() else None,
    )
