"""앱으로 보낼 문서 저장소 (Firestore).

봇 → Firestore 쓰기, 앱 → Firestore 읽기. 봇 서버는 바깥에서 접속할 구멍을 열지 않는다.

- 쓰기 실패는 로그만 남기고 매매를 막지 않는다.
- Firestore는 Decimal을 못 받으므로 to_firestore()로 float 등으로 바꾼다.
- firebase-admin은 동기 API라 asyncio.to_thread로 돌린다.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path
from typing import Any, Protocol

import structlog

log = structlog.get_logger(__name__)


def to_firestore(v: Any) -> Any:
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, dict):
        return {str(k): to_firestore(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [to_firestore(x) for x in v]
    if isinstance(v, float) and (v != v or v in (float("inf"), float("-inf"))):
        return None
    return v


class DocStore(Protocol):
    async def set(self, path: str, data: dict[str, Any], merge: bool = False) -> None: ...

    async def get(self, path: str) -> dict[str, Any] | None: ...

    async def delete(self, path: str) -> None: ...


class MemoryStore:
    """테스트 · Firebase를 끈 경우."""

    def __init__(self) -> None:
        self.docs: dict[str, dict[str, Any]] = {}
        self.writes = 0

    async def set(self, path: str, data: dict[str, Any], merge: bool = False) -> None:
        self.writes += 1
        data = to_firestore(data)
        if merge and path in self.docs:
            self.docs[path].update(data)
        else:
            self.docs[path] = data

    async def get(self, path: str) -> dict[str, Any] | None:
        return self.docs.get(path)

    async def delete(self, path: str) -> None:
        self.docs.pop(path, None)


class FirestoreStore:
    def __init__(self, *, credentials_path: Path, project_id: str) -> None:
        import firebase_admin
        from firebase_admin import credentials, firestore

        cred = credentials.Certificate(str(credentials_path))
        app = firebase_admin.initialize_app(cred, {"projectId": project_id}, name="coinbot")
        self._db = firestore.client(app)

    async def set(self, path: str, data: dict[str, Any], merge: bool = False) -> None:
        try:
            await asyncio.to_thread(self._db.document(path).set, to_firestore(data), merge=merge)
        except Exception as e:  # noqa: BLE001
            log.warning("firestore_write_failed", path=path, error=f"{type(e).__name__}: {e}")

    async def get(self, path: str) -> dict[str, Any] | None:
        try:
            snap = await asyncio.to_thread(self._db.document(path).get)
            return snap.to_dict() if snap.exists else None
        except Exception as e:  # noqa: BLE001
            log.warning("firestore_read_failed", path=path, error=f"{type(e).__name__}: {e}")
            return None

    async def delete(self, path: str) -> None:
        try:
            await asyncio.to_thread(self._db.document(path).delete)
        except Exception as e:  # noqa: BLE001
            log.warning("firestore_delete_failed", path=path, error=f"{type(e).__name__}: {e}")
