"""알림 인터페이스.

실행기·리스크 가드·전략은 텔레그램을 직접 알지 못하고 이 인터페이스만 쓴다.
테스트에서는 RecordingNotifier로 바꿔 끼워 보낸 메시지를 검사한다.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Button:
    text: str
    data: str  # 텔레그램 callback_data (64바이트 이하)


class Notifier(Protocol):
    async def send(self, text: str, buttons: list[Button] | None = None) -> int | None: ...

    async def edit(self, message_id: int, text: str) -> None: ...


@dataclass
class RecordingNotifier:
    sent: list[tuple[str, list[Button] | None]] = field(default_factory=list)
    edits: list[tuple[int, str]] = field(default_factory=list)
    _next_id: int = 100

    async def send(self, text: str, buttons: list[Button] | None = None) -> int | None:
        self.sent.append((text, buttons))
        self._next_id += 1
        return self._next_id

    async def edit(self, message_id: int, text: str) -> None:
        self.edits.append((message_id, text))

    def texts(self) -> list[str]:
        return [t for t, _ in self.sent]


class LogNotifier:
    """텔레그램을 끈 경우: 메시지를 로그로만 남긴다."""

    def __init__(self) -> None:
        import structlog

        self._log = structlog.get_logger("notify")

    async def send(self, text: str, buttons: list[Button] | None = None) -> int | None:
        self._log.info("notify", text=text)
        return None

    async def edit(self, message_id: int, text: str) -> None:
        self._log.info("notify_edit", text=text)
