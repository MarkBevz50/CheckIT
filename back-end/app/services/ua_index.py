"""UA-ID -> tender ID (hex) resolution through our own table (E1.7a).

The official Prozorro API knows tenders by a 32-character ID only (`GET /tenders/<UA-ID>` is a 404), while people
know them by the public UA-ID. Until the full index is built from the official feed (E1.7b), a UA-ID is resolved in
this order:

1. a 32-character hex ID is accepted as it is, nothing to resolve;
2. our own table `tender_ids`;
3. only when ``UA_ID_EXTERNAL_LOOKUP`` is on (local and staging, off in production): the public tender page of
   Clarity Project, at most once per second, and the answer is stored, so each tender is asked at most once;
4. otherwise a clear 404 that says the index does not have it yet and that a hex ID is accepted.

The licence of Clarity Project forbids automatic collection (clause 3.10), so step 3 is a temporary measure that
disappears with E1.7b.
"""

import asyncio
import logging
import re
import time
from datetime import datetime
from typing import Optional

import httpx
from fastapi import HTTPException

from app.core.config import settings

logger = logging.getLogger(__name__)

HEX_ID = re.compile(r"^[0-9a-fA-F]{32}$")

NOT_IN_INDEX = (
    "Цього UA-ID поки немає в нашому індексі, індекс поповнюється. Можна ввести 32-символьний ID тендера "
    "(його видно в адресі API Prozorro: public.api.openprocurement.org/api/2.5/tenders/<ID>) або спробувати пізніше."
)

# the external source may be asked at most once per this many seconds (tests set it to 0)
EXTERNAL_MIN_INTERVAL = 1.0
_external_lock = asyncio.Lock()
_last_external_call = 0.0


class MemoryTenderIdStore:
    """A dictionary in place of the table: for tests."""

    def __init__(self):
        self.rows = {}

    async def get(self, ua_id: str) -> Optional[str]:
        return self.rows.get(ua_id, (None,))[0]

    async def save(self, ua_id: str, hex_id: str, source: str) -> None:
        self.rows.setdefault(ua_id, (hex_id, source, datetime.utcnow()))


class DbTenderIdStore:
    """The table `tender_ids`; every call uses its own short session."""

    def __init__(self, session_factory=None):
        self._factory = session_factory

    def _session(self):
        if self._factory is not None:
            return self._factory()
        from app.database import SessionLocal

        return SessionLocal()

    async def get(self, ua_id: str) -> Optional[str]:
        from sqlalchemy import select

        from app.models.tender import TenderId

        async with self._session() as session:
            return (await session.execute(select(TenderId.hex_id).where(TenderId.ua_id == ua_id))).scalar_one_or_none()

    async def save(self, ua_id: str, hex_id: str, source: str) -> None:
        from sqlalchemy.dialects.postgresql import insert

        from app.models.tender import TenderId

        async with self._session() as session:
            statement = insert(TenderId).values(ua_id=ua_id, hex_id=hex_id, source=source, resolved_at=datetime.utcnow())
            await session.execute(statement.on_conflict_do_nothing(index_elements=["ua_id"]))
            await session.commit()


_default_store = DbTenderIdStore()


def get_store():
    """The store the application uses (tests replace this function)."""
    return _default_store


async def fetch_from_clarity(ua_id: str) -> str:
    """The public Clarity Project page of a tender; its canonical link holds the hex ID. Temporary (E1.7a)."""
    async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
        try:
            response = await client.get(f"https://clarity-project.info/tender/{ua_id.lower()}")
            response.raise_for_status()
            match = re.search(r"clarity-project\.info/tender/([0-9a-f]{32})", response.text)
            if not match:
                logger.error(f"Hex ID for {ua_id} not found. HTML size: {len(response.text)}")
                raise HTTPException(status_code=404, detail=f"Тендер з ID {ua_id} (hex) не знайдено.")
            return match.group(1)
        except httpx.HTTPStatusError as e:
            logger.error(f"Lookup of the ID failed (aggregator): {e}")
            if e.response.status_code == 404:
                raise HTTPException(status_code=404, detail="Тендер з таким UA-ID не існує")
            raise HTTPException(status_code=502, detail="Помилка при спробі знайти тендер")
        except HTTPException:
            raise
        except Exception as e:
            logger.error(f"Internal error of the ID conversion: {e}")
            raise HTTPException(status_code=500, detail=f"Внутрішня помилка пошуку тендера: {str(e)}")


async def _ask_external(ua_id: str) -> str:
    """One external question at a time, at most one per EXTERNAL_MIN_INTERVAL seconds."""
    global _last_external_call
    async with _external_lock:
        wait = EXTERNAL_MIN_INTERVAL - (time.monotonic() - _last_external_call)
        if wait > 0:
            await asyncio.sleep(wait)
        try:
            return await fetch_from_clarity(ua_id)
        finally:
            _last_external_call = time.monotonic()


def normalize_ua_id(ua_id: str) -> str:
    """The official form of a UA-ID: "UA" in upper case, the rest in lower case (UA-2026-07-03-009246-a)."""
    key = (ua_id or "").strip()
    return "UA" + key[2:].lower() if key[:2].upper() == "UA" else key


async def resolve_ua_id(ua_id: str) -> str:
    """The hex ID of a tender by its UA-ID (or the hex ID itself)."""
    key = (ua_id or "").strip()
    if HEX_ID.match(key):
        return key.lower()
    ua = normalize_ua_id(key)
    store = get_store()
    found = await store.get(ua)
    if found:
        return found
    if settings.ua_id_external_lookup:
        hex_id = await _ask_external(ua)
        await store.save(ua, hex_id, "clarity")
        return hex_id
    raise HTTPException(status_code=404, detail=NOT_IN_INDEX)
