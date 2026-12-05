"""업비트 인증 토큰(JWT) 생성.

업비트 방식 (Open API 문서 기준):
- payload: access_key, nonce(요청마다 새 UUID)
- 파라미터가 있으면: query_hash = SHA512(쿼리 문자열), query_hash_alg = "SHA512"
- 쿼리 문자열은 실제로 보내는 파라미터와 같은 순서·같은 값이어야 한다.
  업비트 공식 예제는 unquote(urlencode(params, doseq=True))를 쓴다.
- HS256으로 secret key 서명, 헤더 `Authorization: Bearer <token>`
"""

from __future__ import annotations

import hashlib
import uuid
from collections.abc import Mapping
from typing import Any
from urllib.parse import unquote, urlencode

import jwt
from pydantic import SecretStr


def build_query_string(params: Mapping[str, Any] | None) -> str:
    if not params:
        return ""
    return unquote(urlencode(list(params.items()), doseq=True))


def make_token(access_key: SecretStr, secret_key: SecretStr, params: Mapping[str, Any] | None = None) -> str:
    payload: dict[str, str] = {
        "access_key": access_key.get_secret_value(),
        "nonce": str(uuid.uuid4()),
    }
    qs = build_query_string(params)
    if qs:
        payload["query_hash"] = hashlib.sha512(qs.encode("utf-8")).hexdigest()
        payload["query_hash_alg"] = "SHA512"
    return jwt.encode(payload, secret_key.get_secret_value(), algorithm="HS256")
