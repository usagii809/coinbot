"""업비트 API 오류 분류.

주문 경로에서 가장 중요한 구분은 "확정 실패"와 "결과 불명"이다.
- 확정 실패(DefinitiveOrderError): 거래소가 주문을 받지 않았다고 확신할 수 있음 → 재시도 금지, 실패 기록.
- 결과 불명(OrderOutcomeUnknown): 타임아웃·5xx·연결 끊김 → 주문이 들어갔을 수도 있음 → identifier로 조회해 확인.
"""

from __future__ import annotations


class UpbitError(Exception):
    """업비트 관련 모든 오류의 기반."""


class UpbitAPIError(UpbitError):
    def __init__(self, status: int, name: str, message: str) -> None:
        super().__init__(f"[{status}] {name}: {message}")
        self.status = status
        self.name = name
        self.message = message


class UpbitRateLimited(UpbitAPIError):
    """429. 재시도 횟수를 다 쓰고도 계속 429일 때 올라온다."""


class UpbitBanned(UpbitAPIError):
    """418. 호출 한도 위반이 반복돼 IP가 일시 차단됨. 즉시 모든 주문을 멈춰야 한다."""


class UpbitNotFound(UpbitAPIError):
    """404. 주문 조회 시 해당 주문이 없음."""


class OrderOutcomeUnknown(UpbitError):
    """주문 요청을 보냈지만 성공 여부를 알 수 없음 (타임아웃, 5xx, 연결 끊김)."""


# 이 이름의 오류는 거래소가 주문을 거부한 것이 확실하므로 재시도하지 않는다.
# (업비트 문서의 에러 코드 기준. 실주문 전에 최신 문서와 대조할 것.)
DEFINITIVE_ORDER_ERROR_NAMES = frozenset(
    {
        "insufficient_funds_bid",
        "insufficient_funds_ask",
        "under_min_total_bid",
        "under_min_total_ask",
        "invalid_query_payload",
        "jwt_verification",
        "expired_access_key",
        "nonce_used",
        "no_authorization_i_p",
        "no_authorization_ip",
        "out_of_scope",
        "invalid_access_key",
        "validation_error",
        "market_does_not_exist",
        "invalid_price_bid",
        "invalid_volume_bid",
    }
)


def is_definitive_order_error(err: UpbitAPIError) -> bool:
    if isinstance(err, (UpbitRateLimited, UpbitBanned)):
        # 429/418은 '받지 않았다'가 맞지만 같은 identifier로 나중에 재시도할 수 있으므로 별도 처리.
        return False
    if 400 <= err.status < 500 and err.name in DEFINITIVE_ORDER_ERROR_NAMES:
        return True
    return False
