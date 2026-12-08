import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.engine import ensure_initialized, simulate_days, reconcile_ledger

TEST_DB_URL = "sqlite:///./test_retail_tycoon.db"
engine = create_engine(TEST_DB_URL, connect_args={"check_same_thread": False})
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


app.dependency_overrides[get_db] = override_get_db
client = TestClient(app)


@pytest.fixture(autouse=True)
def setup_db():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    ensure_initialized(db)
    db.close()
    yield
    Base.metadata.drop_all(bind=engine)


def test_purchase_and_sell_flow():
    state = client.get("/api/state").json()
    store_id = state["stores"][0]["id"]
    initial_cash = state["game"]["cash"]

    # Покупка партии воды (25 руб * 10 шт = 250 руб)
    res_buy = client.post("/api/purchase", json={"store_id": store_id, "product_sku": "WTR-01", "quantity": 10})
    assert res_buy.status_code == 200

    after_buy = client.get("/api/state").json()
    assert after_buy["game"]["cash"] == initial_cash - 250.0
    wtr = next(i for i in after_buy["inventories"] if i["sku"] == "WTR-01")
    assert wtr["quantity"] == 30  # стартовые 20 + 10

    # Продажа воды (55 руб * 5 шт = 275 руб)
    res_sell = client.post("/api/sell", json={"store_id": store_id, "product_sku": "WTR-01", "quantity": 5})
    assert res_sell.status_code == 200

    after_sell = client.get("/api/state").json()
    assert after_sell["game"]["cash"] == initial_cash - 250.0 + 275.0
    wtr_after = next(i for i in after_sell["inventories"] if i["sku"] == "WTR-01")
    assert wtr_after["quantity"] == 25


def test_cannot_sell_missing_stock_or_overdraw_cash():
    state = client.get("/api/state").json()
    store_id = state["stores"][0]["id"]

    # Попытка продать больше, чем есть на полке
    res_err = client.post("/api/sell", json={"store_id": store_id, "product_sku": "WTR-01", "quantity": 999})
    assert res_err.status_code == 400
    assert "Недостаточно остатка" in res_err.json()["detail"]

    # Попытка закупить больше, чем позволяет касса
    res_cash_err = client.post("/api/purchase", json={"store_id": store_id, "product_sku": "SNK-03", "quantity": 1000})
    assert res_cash_err.status_code == 400
    assert "Не хватает денег" in res_cash_err.json()["detail"]


def test_owner_draw_separate_from_operating_profit_and_reconciles():
    state = client.get("/api/state").json()
    store_id = state["stores"][0]["id"]

    client.post("/api/sell", json={"store_id": store_id, "product_sku": "WTR-01", "quantity": 10})
    client.post("/api/owner/draw", json={"amount": 300.0})

    st = client.get("/api/state").json()
    assert st["game"]["owner_wallet"] == 300.0
    assert st["game"]["operating_profit"] == 550.0  # вывод владельцу не уменьшает операционную прибыль

    rec = client.get("/api/reconcile").json()
    assert rec["balanced"] is True
    assert rec["cash_diff"] == 0.0
    assert len(rec["stock_mismatches"]) == 0


def test_automation_rule_and_simulation_reconciliation():
    state = client.get("/api/state").json()
    wtr_inv = next(i for i in state["inventories"] if i["sku"] == "WTR-01")

    # Настраиваем правило автозаказа: если < 18, докупить 20 шт.
    res_cfg = client.post(
        "/api/inventory/settings",
        json={
            "inventory_id": wtr_inv["id"],
            "retail_price": 55.0,
            "auto_enabled": True,
            "reorder_threshold": 18,
            "reorder_qty": 20,
        },
    )
    assert res_cfg.status_code == 200

    # Симулируем 10 игровых дней
    sim = client.post("/api/simulate", json={"days": 10}).json()
    assert sim["ok"] is True
    assert sim["days_simulated"] == 10

    # Сверка бухгалтерии после большого потока операций
    rec = client.get("/api/reconcile").json()
    assert rec["balanced"] is True
    assert rec["cash_diff"] == 0.0
    assert rec["stock_mismatches"] == []


def test_business_progression_from_kiosk_to_chain():
    state = client.get("/api/state").json()
    store_id = state["stores"][0]["id"]

    # Честно зарабатываем выручку и кассу через закупки и продажи (без правки БД вручную)
    for _ in range(10):
        client.post("/api/purchase", json={"store_id": store_id, "product_sku": "SNK-03", "quantity": 100})
        client.post("/api/sell", json={"store_id": store_id, "product_sku": "SNK-03", "quantity": 100})

    # Этап 1 -> Этап 2 (Минимаркет)
    r1 = client.post("/api/upgrade")
    assert r1.status_code == 200
    assert client.get("/api/state").json()["game"]["stage"] == 2

    # Этап 2 -> Этап 3 (Торговая сеть)
    r2 = client.post("/api/upgrade")
    assert r2.status_code == 200
    assert client.get("/api/state").json()["game"]["stage"] == 3

    # Открытие второго филиала сети
    r3 = client.post("/api/branch/open")
    assert r3.status_code == 200
    st = client.get("/api/state").json()
    assert len(st["stores"]) == 2
    assert client.get("/api/reconcile").json()["balanced"] is True
