"""시간 추상화.

모든 모듈은 `datetime.now()`를 직접 부르지 않고 Clock을 주입받는다.
테스트에서 시간을 고정·이동할 수 있게 하고, KST/UTC 혼동을 한 곳에서 막기 위함이다.
DB에는 항상 UTC ISO 문자열로 저장하고, 사람에게 보여줄 때와 '하루/한 달' 경계에만 KST를 쓴다.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo


class Clock:
    def __init__(self, tz: str = "Asia/Seoul") -> None:
        self.tz = ZoneInfo(tz)

    def now_utc(self) -> datetime:
        return datetime.now(timezone.utc)

    def now_local(self) -> datetime:
        return self.now_utc().astimezone(self.tz)

    def local_day_start_utc(self) -> datetime:
        """현지(KST) 기준 오늘 0시를 UTC로."""
        n = self.now_local()
        return n.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)

    def local_month_start_utc(self) -> datetime:
        n = self.now_local()
        return n.replace(day=1, hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)


class FakeClock(Clock):
    """테스트용. advance()로 시간을 움직인다."""

    def __init__(self, start: datetime, tz: str = "Asia/Seoul") -> None:
        super().__init__(tz)
        if start.tzinfo is None:
            raise ValueError("start must be timezone-aware")
        self._now = start.astimezone(timezone.utc)

    def now_utc(self) -> datetime:
        return self._now

    def advance(self, **kwargs: float) -> None:
        self._now += timedelta(**kwargs)

    def set(self, when: datetime) -> None:
        self._now = when.astimezone(timezone.utc)


def to_iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


def from_iso(s: str) -> datetime:
    return datetime.fromisoformat(s)
