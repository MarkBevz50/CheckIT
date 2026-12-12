"""POST /tenders/import/{prozorro_id} on recorded Prozorro tenders, no network, no database."""

from datetime import datetime

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from app.database import get_db
from app.main import app
from app.models.model import User
from app.routers.authorization import get_current_user
from tests.helpers import FakeResponse, load_json

WITH_UNIT_PRICE = "tender_with_unit_price"
SINGLE_ITEM = "tender_single_item_no_unit_price"
MANY_ITEMS = "tender_many_items_no_unit_price"
COMMAS = "tender_price_quotation_commas"  # C04 of the control set: 4 items, names with several commas, priceQuotation
COMMAS_CONTRACT = "contract_price_quotation_commas"


def fixture(name):
    return load_json(f"prozorro/{name}.json")


@pytest.fixture
def external_lookup(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "ua_id_external_lookup", True)


def hex_id(name):
    return fixture(name)["data"]["id"]


class FakeResult:
    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class ImportSession:
    """AsyncSession stand-in: optional pre-existing tender, collects what is saved."""

    def __init__(self, existing=None):
        self.existing = existing
        self.added = []

    async def execute(self, *args, **kwargs):
        return FakeResult(self.existing)

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        pass

    async def refresh(self, obj):
        # what the database would fill in on INSERT
        obj.id = 1
        obj.created_at = obj.updated_at = datetime(2026, 11, 12)
        obj.warranty_required = bool(obj.warranty_required)
        obj.requires_license = bool(obj.requires_license)
        for number, item in enumerate(obj.items, start=1):
            item.id = number


@pytest.fixture
def client_for():
    def make(session=None):
        async def override_db():
            yield session or ImportSession()

        app.dependency_overrides[get_db] = override_db
        app.dependency_overrides[get_current_user] = lambda: User(id=7, name="Test", email="user@example.com")
        return TestClient(app)

    yield make
    app.dependency_overrides.clear()


@pytest.fixture
def prozorro(monkeypatch):
    """Serve the Prozorro API (sync `requests` in prozorro.py) from recorded tenders."""
    import requests

    served = {}

    def fake_get(url, *args, **kwargs):
        for key, body in served.items():
            # a key is a tender id, or "contracts/<id>" for a contract
            if url.endswith(f"/tenders/{key}") or ("/" in key and url.endswith(f"/{key}")):
                return FakeResponse(200, body)
        return FakeResponse(404, {"errors": [{"description": "Not Found"}]})

    monkeypatch.setattr(requests, "get", fake_get)
    return served


@pytest.fixture
def market(monkeypatch):
    """Control the market-price search used when a tender has no unit price."""
    from app.services import parser_service

    state = {"products": [], "queries": []}

    async def fake_search(product_name, **kwargs):
        state["queries"].append(product_name)
        return state["products"]

    monkeypatch.setattr(parser_service, "search_products_async", fake_search)
    return state


def synthetic_tender(tender_id, item_name, unit_price=10.0):
    return {
        "data": {
            "id": tender_id,
            "title": item_name,
            "value": {"amount": unit_price * 2, "currency": "UAH"},
            "procuringEntity": {"name": "Тестовий замовник"},
            "items": [
                {"description": item_name, "quantity": 2.0, "unit": {"name": "шт", "value": {"amount": unit_price}}}
            ],
        }
    }


# ---- prices -----------------------------------------------------------

def test_unit_price_from_the_tender_is_kept(client_for, prozorro, market):
    prozorro[hex_id(WITH_UNIT_PRICE)] = fixture(WITH_UNIT_PRICE)
    response = client_for().post(f"/tenders/import/{hex_id(WITH_UNIT_PRICE)}")

    assert response.status_code == 201
    body = response.json()
    assert body["prozorro_id"] == hex_id(WITH_UNIT_PRICE)
    assert body["tender_type"] == "product"
    assert body["expected_cost"] == 35.0
    assert body["customer_name"].startswith("КОМУНАЛЬНЕ НЕКОМЕРЦІЙНЕ")
    [item] = body["items"]
    assert (item["unit_price"], item["price_source"], item["quantity"]) == (35.0, "tender", 1.0)
    assert market["queries"] == []  # no market search when the tender has a price


def test_single_item_price_is_derived_from_the_total(client_for, prozorro, market):
    prozorro[hex_id(SINGLE_ITEM)] = fixture(SINGLE_ITEM)
    response = client_for().post(f"/tenders/import/{hex_id(SINGLE_ITEM)}")

    assert response.status_code == 201
    [item] = response.json()["items"]
    assert item["price_source"] == "tender"
    assert item["quantity"] == 45.0
    assert item["unit_price"] == pytest.approx(150787.58 / 45)
    assert response.json()["total_amount"] == pytest.approx(150787.58)


def test_a_tender_with_many_items_and_no_prices_keeps_every_item_unpriced(client_for, prozorro, market):
    # the recorded multi-item tender has 11 items and no unit prices (names with commas used to send the importer to the
    # documents and drop items); nothing is estimated from the market any more
    prozorro[hex_id(MANY_ITEMS)] = fixture(MANY_ITEMS)
    market["products"] = [{"price": 100.0}, {"price_on_sale": 80.0}, {"price": 120.0}]
    response = client_for().post(f"/tenders/import/{hex_id(MANY_ITEMS)}")

    assert response.status_code == 201
    items = response.json()["items"]
    assert len(items) == 11
    assert {(i["unit_price"], i["price_source"]) for i in items} == {(None, "unknown")}
    assert market["queries"] == []  # the import does not search the stores any more


# ---- E1.11: items with commas in names, prices from the contract ---------

def serve_commas_tender(prozorro, contract=True):
    prozorro[hex_id(COMMAS)] = fixture(COMMAS)
    if contract:
        prozorro["contracts/" + fixture(COMMAS_CONTRACT)["data"]["id"]] = fixture(COMMAS_CONTRACT)


def test_no_item_is_lost_because_of_commas_in_names(client_for, prozorro, market):
    # C04: "Порошок гірчичний, сорт перший, ДСТУ 4842" has 3 parts; the old rule dropped it and every item after it
    serve_commas_tender(prozorro, contract=False)
    response = client_for().post(f"/tenders/import/{hex_id(COMMAS)}")

    assert response.status_code == 201
    items = response.json()["items"]
    assert [i["name"] for i in items] == [
        "Кетчуп", "Перець чорний, мелений", "Порошок гірчичний, сорт перший, ДСТУ 4842", "Оцет столовий (розчин оцтової кислоти), 9%",
    ]
    assert response.json()["skipped_items"] == []


def test_without_a_contract_the_catalogue_items_have_no_price_and_no_market_estimate(client_for, prozorro, market):
    serve_commas_tender(prozorro, contract=False)
    market["products"] = [{"price": 100.0}]
    items = client_for().post(f"/tenders/import/{hex_id(COMMAS)}").json()["items"]

    assert {(i["unit_price"], i["price_source"]) for i in items} == {(None, "unknown")}
    assert market["queries"] == []


def test_unit_prices_come_from_the_contract_with_their_vat_flag(client_for, prozorro, market):
    serve_commas_tender(prozorro)
    items = client_for().post(f"/tenders/import/{hex_id(COMMAS)}").json()["items"]

    assert [(i["unit_price"], i["price_source"], i["price_vat_included"]) for i in items] == [
        (57.0, "contract", False), (0.246, "contract", False), (87.0, "contract", False), (45.0, "contract", False),
    ]
    assert market["queries"] == []


def tender_with_items(tender_id, items, contracts=(), total=100.0):
    return {"data": {
        "id": tender_id, "title": "Тест", "value": {"amount": total, "currency": "UAH", "valueAddedTaxIncluded": True},
        "procuringEntity": {"name": "Замовник"}, "contracts": list(contracts),
        "items": [{"id": i["id"], "description": i["name"], "quantity": i.get("quantity", 2.0),
                   "unit": {"name": "шт", **({"value": {"amount": i["price"], "valueAddedTaxIncluded": False}} if "price" in i else {})}}
                  for i in items],
    }}


def contract_with(contract_id, prices, value=None, item_vat=True):
    """A contract; ``value`` is its value with amount / amountNet, ``item_vat`` the flag of the item prices."""
    data = {"id": contract_id, "status": "active", "items": [
        {"id": item_id, "unit": {"value": {"amount": amount, "valueAddedTaxIncluded": item_vat}}} for item_id, amount in prices.items()
    ]}
    if value is not None:
        data["value"] = value
    return {"data": data}


def test_price_in_the_tender_wins_over_the_contract(client_for, prozorro, market):
    prozorro["t1"] = tender_with_items("t1", [{"id": "i1", "name": "Сир", "price": 10.0}, {"id": "i2", "name": "Масло"}],
                                       contracts=[{"id": "c1", "status": "active"}])
    prozorro["contracts/c1"] = contract_with("c1", {"i1": 99.0, "i2": 20.0})
    first, second = client_for().post("/tenders/import/t1").json()["items"]

    assert (first["unit_price"], first["price_source"], first["price_vat_included"]) == (10.0, "tender", False)
    assert (second["unit_price"], second["price_source"], second["price_vat_included"]) == (20.0, "contract", True)


def test_contract_price_wins_over_the_price_derived_from_the_lot(client_for, prozorro, market):
    prozorro["t2"] = tender_with_items("t2", [{"id": "i1", "name": "Сир", "quantity": 4.0}], contracts=[{"id": "c1", "status": "active"}], total=100.0)
    prozorro["contracts/c1"] = contract_with("c1", {"i1": 30.0})
    [item] = client_for().post("/tenders/import/t2").json()["items"]

    assert (item["unit_price"], item["price_source"]) == (30.0, "contract")  # not 100 / 4 = 25


def test_a_single_item_without_a_contract_price_uses_the_lot_total(client_for, prozorro, market):
    prozorro["t3"] = tender_with_items("t3", [{"id": "i1", "name": "Сир", "quantity": 4.0}], total=100.0)
    [item] = client_for().post("/tenders/import/t3").json()["items"]

    assert (item["unit_price"], item["price_source"], item["price_vat_included"]) == (25.0, "tender", True)


def test_cancelled_contracts_and_unreadable_contracts_give_no_price(client_for, prozorro, market):
    prozorro["t4"] = tender_with_items("t4", [{"id": "i1", "name": "Сир"}, {"id": "i2", "name": "Масло"}],
                                       contracts=[{"id": "gone", "status": "cancelled"}, {"id": "missing", "status": "active"}])
    prozorro["contracts/gone"] = contract_with("gone", {"i1": 5.0, "i2": 6.0})  # served, but cancelled: ignored
    response = client_for().post("/tenders/import/t4")  # contracts/missing is a 404

    assert response.status_code == 201
    assert {(i["unit_price"], i["price_source"]) for i in response.json()["items"]} == {(None, "unknown")}


def test_an_item_without_a_name_is_reported_not_silently_dropped(client_for, prozorro, market):
    prozorro["t5"] = tender_with_items("t5", [{"id": "i1", "name": "Сир", "price": 10.0}, {"id": "i2", "name": " ", "price": 5.0}])
    body = client_for().post("/tenders/import/t5").json()

    assert [i["name"] for i in body["items"]] == ["Сир"]
    assert body["skipped_items"] == [{"position": 2, "name": "", "reason": "позиція без назви"}]


# ---- classification ---------------------------------------------------

@pytest.mark.parametrize(
    "item_name, expected",
    [
        ("Послуги з прибирання приміщень", "service"),
        ("Капітальний ремонт даху", "work"),
        ("Молоко пастеризоване", "product"),
    ],
)
def test_tender_type_is_classified_from_item_names(client_for, prozorro, market, item_name, expected):
    prozorro["abc123"] = synthetic_tender("abc123", item_name)
    response = client_for().post("/tenders/import/abc123")
    assert response.status_code == 201
    assert response.json()["tender_type"] == expected


# ---- errors -----------------------------------------------------------

def test_duplicate_import_is_rejected_with_409(client_for, prozorro, market):
    prozorro[hex_id(WITH_UNIT_PRICE)] = fixture(WITH_UNIT_PRICE)
    response = client_for(ImportSession(existing=object())).post(f"/tenders/import/{hex_id(WITH_UNIT_PRICE)}")
    assert response.status_code == 409


def test_unknown_tender_returns_404(client_for, prozorro, market):
    response = client_for().post("/tenders/import/ffffffffffffffffffffffffffffffff")
    assert response.status_code == 404


# ---- UA-ID resolution through Clarity Project -------------------------

UA_ID = "UA-2026-09-10-000098-a"
CLARITY_URL = f"https://clarity-project.info/tender/{UA_ID.lower()}"


@respx.mock
def test_ua_id_is_resolved_to_the_hex_id(client_for, prozorro, market, external_lookup):
    prozorro[hex_id(WITH_UNIT_PRICE)] = fixture(WITH_UNIT_PRICE)
    page = f'<link rel="canonical" href="https://clarity-project.info/tender/{hex_id(WITH_UNIT_PRICE)}"/>'
    route = respx.get(CLARITY_URL).mock(return_value=httpx.Response(200, text=page))

    response = client_for().post(f"/tenders/import/{UA_ID}")

    assert route.called
    assert response.status_code == 201
    assert response.json()["prozorro_id"] == UA_ID


@respx.mock
def test_unknown_ua_id_returns_404(client_for, prozorro, market, external_lookup):
    respx.get(CLARITY_URL).mock(return_value=httpx.Response(404))
    assert client_for().post(f"/tenders/import/{UA_ID}").status_code == 404


@respx.mock
def test_clarity_outage_returns_502(client_for, prozorro, market, external_lookup):
    respx.get(CLARITY_URL).mock(return_value=httpx.Response(503))
    assert client_for().post(f"/tenders/import/{UA_ID}").status_code == 502


@respx.mock
def test_page_without_hex_id_returns_404(client_for, prozorro, market, external_lookup):
    respx.get(CLARITY_URL).mock(return_value=httpx.Response(200, text="<html>nothing</html>"))
    assert client_for().post(f"/tenders/import/{UA_ID}").status_code == 404


# ---- E1.8: the VAT basis of the prices -------------------------------------

def import_one(client_for, prozorro, tender_id, contract_value, item_vat=False, price=100.0):
    prozorro[tender_id] = tender_with_items(tender_id, [{"id": "i1", "name": "Сир"}], contracts=[{"id": "c1", "status": "active"}])
    prozorro["contracts/c1"] = contract_with("c1", {"i1": price}, value=contract_value, item_vat=item_vat)
    [item] = client_for().post(f"/tenders/import/{tender_id}").json()["items"]
    return item


def test_a_contract_with_vat_gives_the_factor_from_the_contract_not_the_rate(client_for, prozorro, market):
    # amount > amountNet: the supplier charges VAT; the factor is amount / amountNet (here 1.07, not the 20% rate)
    item = import_one(client_for, prozorro, "v1", {"amount": 107.0, "amountNet": 100.0})
    assert (item["price_source"], item["price_vat_basis"]) == ("contract", "contract_factor")
    assert item["price_vat_factor"] == pytest.approx(1.07)


def test_the_c04_contract_has_a_vat_payer_supplier(client_for, prozorro, market):
    serve_commas_tender(prozorro)
    items = client_for().post(f"/tenders/import/{hex_id(COMMAS)}").json()["items"]
    assert {i["price_vat_basis"] for i in items} == {"contract_factor"}
    assert all(i["price_vat_factor"] == pytest.approx(213660 / 178050) for i in items)  # 1.2, taken from the contract


def test_a_contract_of_a_non_vat_payer_is_not_multiplied(client_for, prozorro, market):
    # amount == amountNet: no VAT is charged, the price is what is really paid
    item = import_one(client_for, prozorro, "v2", {"amount": 100.0, "amountNet": 100.0})
    assert (item["price_vat_basis"], item["price_vat_factor"]) == ("no_vat_payer", 1.0)


def test_a_contract_without_amount_net_has_an_unknown_basis(client_for, prozorro, market):
    item = import_one(client_for, prozorro, "v3", {"amount": 100.0})
    assert (item["price_vat_basis"], item["price_vat_factor"]) == ("unknown", None)


def test_a_contract_price_with_vat_is_included(client_for, prozorro, market):
    item = import_one(client_for, prozorro, "v4", {"amount": 120.0, "amountNet": 100.0}, item_vat=True)
    assert (item["price_vat_basis"], item["price_vat_factor"]) == ("included", None)


def test_tender_prices_use_the_rate_estimate_when_without_vat(client_for, prozorro, market):
    prozorro["v5"] = tender_with_items("v5", [{"id": "i1", "name": "Сир", "price": 10.0}])  # unit value flag False
    [item] = client_for().post("/tenders/import/v5").json()["items"]
    assert (item["price_source"], item["price_vat_basis"]) == ("tender", "rate_estimate")


def test_the_tender_remembers_the_vat_flag_of_its_budget(client_for, prozorro, market):
    prozorro[hex_id(MANY_ITEMS)] = fixture(MANY_ITEMS)  # the recorded priceQuotation tender: value without VAT
    assert client_for().post(f"/tenders/import/{hex_id(MANY_ITEMS)}").json()["vat_included"] is False
    prozorro[hex_id(SINGLE_ITEM)] = fixture(SINGLE_ITEM)  # aboveThreshold: value with VAT
    assert client_for().post(f"/tenders/import/{hex_id(SINGLE_ITEM)}").json()["vat_included"] is True


@pytest.mark.parametrize("value", [{"amount": 90.0, "amountNet": 100.0}, {"amount": 125.0, "amountNet": 100.0}])
def test_an_inconsistent_contract_value_is_a_data_error_and_nothing_is_multiplied(client_for, prozorro, market, value):
    # amount < amountNet, or amount / amountNet above 1.21: the basis is unknown, the price is not multiplied
    item = import_one(client_for, prozorro, "v6", value)
    assert (item["price_vat_basis"], item["price_vat_factor"]) == ("unknown", None)


@pytest.mark.parametrize("amount, expected", [(120.0, "contract_factor"), (121.0, "contract_factor"), (121.5, "unknown"), (99.99, "unknown")])
def test_the_contract_factor_limits(amount, expected):
    from app.prozorro_functionality.prozorro import contract_vat_basis

    assert contract_vat_basis(False, {"amount": amount, "amountNet": 100.0})[0] == expected


def test_the_prozorro_unit_code_is_stored_with_the_item(client_for, prozorro, market):
    serve_commas_tender(prozorro, contract=False)
    items = client_for().post(f"/tenders/import/{hex_id(COMMAS)}").json()["items"]
    assert [i["unit_code"] for i in items] == ["KGM", "GRM", "KGM", "LTR"]


def test_an_item_without_a_unit_code_keeps_none(client_for, prozorro, market):
    prozorro["u1"] = tender_with_items("u1", [{"id": "i1", "name": "Сир", "price": 10.0}])
    [item] = client_for().post("/tenders/import/u1").json()["items"]
    assert item["unit_code"] is None


def test_the_cpv_of_each_item_is_stored_with_its_scheme(client_for, prozorro, market):
    serve_commas_tender(prozorro, contract=False)
    items = client_for().post(f"/tenders/import/{hex_id(COMMAS)}").json()["items"]
    assert [i["dk_code"] for i in items] == ["15870000-7"] * 4
    assert all(i["extra_data"] == {"classification_scheme": "ДК021"} for i in items)


def test_an_item_without_a_classification_has_no_cpv(client_for, prozorro, market):
    prozorro["k1"] = tender_with_items("k1", [{"id": "i1", "name": "Сир", "price": 10.0}])
    [item] = client_for().post("/tenders/import/k1").json()["items"]
    assert item["dk_code"] is None and item["extra_data"] is None


def test_each_item_keeps_its_own_cpv_in_a_mixed_tender(client_for, prozorro, market):
    body = tender_with_items("k2", [{"id": "i1", "name": "Сир", "price": 10.0}, {"id": "i2", "name": "Фарба", "price": 20.0}])
    body["data"]["items"][0]["classification"] = {"scheme": "ДК021", "id": "15540000-5"}
    body["data"]["items"][1]["classification"] = {"scheme": "ДК021", "id": "44810000-1"}
    prozorro["k2"] = body
    items = client_for().post("/tenders/import/k2").json()["items"]
    assert [i["dk_code"] for i in items] == ["15540000-5", "44810000-1"]
