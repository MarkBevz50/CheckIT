"""UA-ID -> tender ID through our own table; Clarity only behind a flag, once per tender (E1.7a)."""

import asyncio
import os
import time

import httpx
import pytest
import respx
from fastapi import HTTPException

from app.core.config import settings
from app.services import ua_index
from tests.test_import_tender import ImportSession, client_for, fixture, hex_id, market, prozorro  # noqa: F401

UA = "UA-2026-07-03-009246-a"
HEX = "4c5f73889f074f5a95ea82a0090dce69"
CLARITY = f"https://clarity-project.info/tender/{UA.lower()}"
PAGE = f'<link rel="canonical" href="https://clarity-project.info/tender/{HEX}"/>'


def resolve(ua_id):
    return asyncio.run(ua_index.resolve_ua_id(ua_id))


@pytest.fixture
def external(monkeypatch):
    monkeypatch.setattr(settings, "ua_id_external_lookup", True)


# ---- the order of resolution -----------------------------------------------

@respx.mock
def test_a_hex_id_is_accepted_as_it_is_without_the_table_the_flag_or_the_network():
    assert resolve(HEX) == HEX
    assert resolve(HEX.upper()) == HEX  # normalized to lower case


@respx.mock
def test_the_own_table_is_asked_first_and_the_network_is_not_touched(ua_index_in_memory, external):
    asyncio.run(ua_index_in_memory.save(UA, HEX, "own_feed"))
    assert resolve(UA.upper()) == HEX  # the callers pass the UA-ID in upper case: it is normalized to the official form
    assert resolve(UA.lower()) == HEX
    # no route is mocked: any request would fail respx


@respx.mock
def test_an_unknown_ua_id_with_the_lookup_off_is_a_clear_404_that_suggests_the_hex_id():
    with pytest.raises(HTTPException) as caught:
        resolve(UA)
    assert caught.value.status_code == 404
    assert "32-символьний ID" in caught.value.detail and "індекс" in caught.value.detail


@respx.mock
def test_with_the_lookup_on_each_tender_is_asked_once_and_the_answer_is_stored(external, ua_index_in_memory):
    route = respx.get(CLARITY).mock(return_value=httpx.Response(200, text=PAGE))
    assert resolve(UA) == HEX
    assert resolve(UA) == HEX
    assert resolve(UA.lower()) == HEX
    assert route.call_count == 1
    assert ua_index_in_memory.rows[UA][:2] == (HEX, "clarity")


@respx.mock
@pytest.mark.parametrize("answer", [httpx.Response(404), httpx.Response(503), httpx.Response(200, text="<html></html>")])
def test_a_failed_external_answer_is_not_stored(external, ua_index_in_memory, answer):
    respx.get(CLARITY).mock(return_value=answer)
    with pytest.raises(HTTPException):
        resolve(UA)
    assert ua_index_in_memory.rows == {}


@respx.mock
def test_the_external_source_is_asked_at_most_once_per_interval(external, monkeypatch):
    monkeypatch.setattr(ua_index, "EXTERNAL_MIN_INTERVAL", 0.2)
    other = "UA-2026-07-03-000001-a"
    respx.get(CLARITY).mock(return_value=httpx.Response(200, text=PAGE))
    respx.get(f"https://clarity-project.info/tender/{other.lower()}").mock(return_value=httpx.Response(200, text=PAGE))

    async def two():
        started = time.monotonic()
        await ua_index.resolve_ua_id(UA)
        await ua_index.resolve_ua_id(other)
        return time.monotonic() - started

    assert asyncio.run(two()) >= 0.19


# ---- through the application ------------------------------------------------

@respx.mock
def test_import_accepts_a_hex_id_with_the_lookup_off(client_for, prozorro, market):  # noqa: F811
    prozorro[hex_id("tender_with_unit_price")] = fixture("tender_with_unit_price")
    response = client_for().post(f"/tenders/import/{hex_id('tender_with_unit_price')}")
    assert response.status_code == 201


@respx.mock
def test_import_of_an_unindexed_ua_id_with_the_lookup_off_says_so(client_for, prozorro, market):  # noqa: F811
    response = client_for().post(f"/tenders/import/{UA}")
    assert response.status_code == 404
    assert "32-символьний ID" in response.json()["detail"]


# ---- the table itself (real PostgreSQL) -------------------------------------

TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="module")
def database():
    if not TEST_DATABASE_URL:
        if os.environ.get("CI"):
            pytest.fail("TEST_DATABASE_URL must be set in CI: the tender_ids table is tested on a real PostgreSQL")
        pytest.skip("set TEST_DATABASE_URL to an empty Postgres database")
    from alembic import command

    from tests.test_migrations import alembic_config

    cfg = alembic_config(database_url=TEST_DATABASE_URL)
    command.upgrade(cfg, "head")
    yield TEST_DATABASE_URL
    command.downgrade(cfg, "base")


def test_the_table_keeps_the_first_answer_for_a_ua_id_and_returns_none_for_unknown(database):
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import NullPool

    async def scenario():
        engine = create_async_engine(TEST_DATABASE_URL, poolclass=NullPool)
        store = ua_index.DbTenderIdStore(sessionmaker(bind=engine, class_=AsyncSession, expire_on_commit=False))
        try:
            assert await store.get(UA) is None
            await store.save(UA, HEX, "clarity")
            await store.save(UA, "f" * 32, "own_feed")  # a second answer does not overwrite and does not fail
            return await store.get(UA)
        finally:
            await engine.dispose()

    assert asyncio.run(scenario()) == HEX
