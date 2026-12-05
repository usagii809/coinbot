"""구조화 로깅 (JSON 한 줄 = 이벤트 하나).

- stdout으로만 출력하고, 보관·회전은 Docker 로그 드라이버가 맡는다.
- 키 이름에 secret/token/key/authorization/signature가 들어간 필드는 값을 가린다.
  (예: access_key, bot_token, Authorization 헤더)
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Any

import structlog

_SENSITIVE = re.compile(r"(secret|token|authorization|signature|password|(^|_)key$|access_key)", re.IGNORECASE)
_REDACTED = "***"


def _redact_value(key: str, value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _redact_value(str(k), v) for k, v in value.items()}
    if _SENSITIVE.search(key):
        return _REDACTED
    return value


def redact_processor(_logger: Any, _method: str, event_dict: dict[str, Any]) -> dict[str, Any]:
    for k in list(event_dict.keys()):
        if k == "event":
            continue
        event_dict[k] = _redact_value(k, event_dict[k])
    return event_dict


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=getattr(logging, level))
    # httpx는 요청 URL을 INFO로 찍는데, 쿼리에 민감정보가 섞일 여지를 없애기 위해 WARNING으로 올린다.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("websockets").setLevel(logging.WARNING)
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            redact_processor,
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            structlog.processors.JSONRenderer(ensure_ascii=False),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(getattr(logging, level)),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )
