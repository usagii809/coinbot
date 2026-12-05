"""요청 그룹별 호출 한도.

업비트는 API 그룹마다 초당 호출 한도가 다르고, 응답 헤더 `Remaining-Req`로 남은 횟수를 알려준다.
  예) Remaining-Req: group=default; min=1800; sec=29

두 겹으로 막는다.
1. 클라이언트 쪽 토큰 버킷: 설정한 초당 한도를 넘는 요청은 보내기 전에 기다린다.
2. 서버 헤더: `sec`가 0~1이면 다음 초까지 쉰다 (다른 프로그램이 같은 키/IP를 쓰는 경우 대비).

기본 한도(초당)는 2026년 6월 기준 지식이다. 실주문 전 업비트 문서로 확인할 것.
"""

from __future__ import annotations

import asyncio
import re
import time
from dataclasses import dataclass, field

# 그룹명 → 초당 허용 횟수 (보수적으로 문서값보다 약간 낮게 잡음)
DEFAULT_GROUP_LIMITS: dict[str, float] = {
    "quotation": 8.0,  # 시세 조회 (문서상 초당 10)
    "exchange": 20.0,  # 계좌·주문 조회 (문서상 초당 30)
    "order": 5.0,  # 주문 생성 (문서상 초당 8)
}

_REMAINING_RE = re.compile(r"group=(?P<group>[\w-]+);\s*min=(?P<min>\d+);\s*sec=(?P<sec>\d+)")


@dataclass
class RemainingReq:
    group: str
    per_min: int
    per_sec: int


def parse_remaining_req(header: str | None) -> RemainingReq | None:
    if not header:
        return None
    m = _REMAINING_RE.search(header)
    if not m:
        return None
    return RemainingReq(group=m["group"], per_min=int(m["min"]), per_sec=int(m["sec"]))


@dataclass
class TokenBucket:
    rate: float  # 초당 토큰
    capacity: float
    _tokens: float = field(init=False)
    _updated: float = field(init=False)
    _lock: asyncio.Lock = field(init=False, default_factory=asyncio.Lock)

    def __post_init__(self) -> None:
        self._tokens = self.capacity
        self._updated = time.monotonic()

    async def acquire(self) -> None:
        async with self._lock:
            while True:
                now = time.monotonic()
                self._tokens = min(self.capacity, self._tokens + (now - self._updated) * self.rate)
                self._updated = now
                if self._tokens >= 1:
                    self._tokens -= 1
                    return
                await asyncio.sleep((1 - self._tokens) / self.rate)


class RateLimiter:
    def __init__(self, limits: dict[str, float] | None = None) -> None:
        self._buckets = {g: TokenBucket(rate=r, capacity=max(1.0, r)) for g, r in (limits or DEFAULT_GROUP_LIMITS).items()}
        self._pause_until: dict[str, float] = {}

    async def acquire(self, group: str) -> None:
        pause = self._pause_until.get(group, 0.0) - time.monotonic()
        if pause > 0:
            await asyncio.sleep(pause)
        await self._buckets[group].acquire()

    def observe(self, group: str, header: str | None) -> None:
        """응답의 Remaining-Req를 반영. 초당 잔여가 거의 없으면 다음 초까지 그 그룹을 멈춘다."""
        rr = parse_remaining_req(header)
        if rr is not None and rr.per_sec <= 1:
            self._pause_until[group] = time.monotonic() + 1.0

    def penalize(self, group: str, seconds: float) -> None:
        """429를 받으면 그 그룹 전체를 잠시 멈춘다."""
        self._pause_until[group] = max(self._pause_until.get(group, 0.0), time.monotonic() + seconds)
