"""텔레그램 봇 (알림 + 명령).

- 메시지 발송: 실패해도 매매를 멈추지 않는다 (3회 재시도 후 로그만 남김).
- 명령은 롱 폴링(getUpdates)으로 받는다. 서버에 외부 접속 포트를 열 필요가 없다.
- 설정의 chat_id · allowed_user_ids가 아닌 곳에서 온 입력은 무시하고 기록한다.

명령
  /status  지금 상태 요약
  /pause   실전 주문 중지
  /resume  실전 주문 재개 (확인 버튼을 한 번 더 눌러야 함)
"""

from __future__ import annotations

import asyncio
import html
import time
from collections.abc import Awaitable, Callable

import httpx
import structlog
from pydantic import SecretStr

from .base import Button

log = structlog.get_logger(__name__)

CommandHandler = Callable[[str, int], Awaitable[str | None]]
CallbackHandler = Callable[[str, int], Awaitable[str | None]]


class TelegramNotifier:
    def __init__(
        self,
        *,
        token: SecretStr,
        chat_id: int,
        allowed_user_ids: list[int],
        api_base: str = "https://api.telegram.org",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.chat_id = chat_id
        self.allowed = set(allowed_user_ids)
        # 토큰이 URL에 들어가므로 httpx 로그 레벨을 WARNING으로 올려둔다 (logging_setup).
        self._http = httpx.AsyncClient(base_url=f"{api_base}/bot{token.get_secret_value()}", timeout=60.0, transport=transport)
        self._last_send = 0.0
        self._send_lock = asyncio.Lock()
        self.on_command: CommandHandler | None = None
        self.on_callback: CallbackHandler | None = None

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _call(self, method: str, payload: dict) -> dict | None:
        delay = 1.0
        for attempt in range(3):
            try:
                r = await self._http.post(f"/{method}", json=payload, timeout=15.0)
                data = r.json()
                if data.get("ok"):
                    return data.get("result")
                if r.status_code == 429:
                    delay = float(data.get("parameters", {}).get("retry_after", delay))
                else:
                    log.warning("telegram_api_error", method=method, status=r.status_code, desc=data.get("description"))
                    return None
            except (httpx.HTTPError, ValueError) as e:
                log.warning("telegram_call_failed", method=method, attempt=attempt + 1, error=type(e).__name__)
            await asyncio.sleep(delay)
            delay *= 2
        return None

    async def send(self, text: str, buttons: list[Button] | None = None) -> int | None:
        async with self._send_lock:
            # 한 채팅에 초당 1건 정도로 (텔레그램 권장)
            wait = 1.0 - (time.monotonic() - self._last_send)
            if wait > 0:
                await asyncio.sleep(wait)
            payload: dict = {"chat_id": self.chat_id, "text": html.escape(text), "parse_mode": "HTML", "disable_web_page_preview": True}
            if buttons:
                payload["reply_markup"] = {"inline_keyboard": [[{"text": b.text, "callback_data": b.data} for b in buttons]]}
            res = await self._call("sendMessage", payload)
            self._last_send = time.monotonic()
            return int(res["message_id"]) if res else None

    async def edit(self, message_id: int, text: str) -> None:
        await self._call("editMessageText", {"chat_id": self.chat_id, "message_id": message_id, "text": html.escape(text), "parse_mode": "HTML"})

    async def poll(self, get_offset: Callable[[], int], set_offset: Callable[[int], None]) -> None:
        while True:
            try:
                r = await self._http.post(
                    "/getUpdates",
                    json={"offset": get_offset(), "timeout": 50, "allowed_updates": ["message", "callback_query"]},
                    timeout=65.0,
                )
                data = r.json()
                for upd in data.get("result", []):
                    set_offset(int(upd["update_id"]) + 1)
                    await self._handle(upd)
            except asyncio.CancelledError:
                raise
            except Exception as e:  # noqa: BLE001
                log.warning("telegram_poll_failed", error=type(e).__name__)
                await asyncio.sleep(5)

    async def _handle(self, upd: dict) -> None:
        if "message" in upd:
            m = upd["message"]
            uid, cid, text = m.get("from", {}).get("id"), m.get("chat", {}).get("id"), (m.get("text") or "").strip()
            if cid != self.chat_id or uid not in self.allowed:
                log.warning("telegram_unauthorized_message", user_id=uid, chat_id=cid)
                return
            if text.startswith("/") and self.on_command:
                reply = await self.on_command(text.split()[0].split("@")[0], uid)
                if reply:
                    await self.send(reply, self._buttons_for(text))
        elif "callback_query" in upd:
            q = upd["callback_query"]
            uid = q.get("from", {}).get("id")
            cid = q.get("message", {}).get("chat", {}).get("id")
            await self._call("answerCallbackQuery", {"callback_query_id": q["id"]})
            if cid != self.chat_id or uid not in self.allowed:
                log.warning("telegram_unauthorized_callback", user_id=uid, chat_id=cid)
                return
            if self.on_callback:
                reply = await self.on_callback(q.get("data", ""), uid)
                if reply:
                    await self.edit(q["message"]["message_id"], reply)

    @staticmethod
    def _buttons_for(text: str) -> list[Button] | None:
        if text.startswith("/resume"):
            return [Button("재개 확인", "resume:confirm"), Button("취소", "resume:cancel")]
        return None
