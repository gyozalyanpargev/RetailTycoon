from fastapi import FastAPI, Depends, HTTPException, Request, Query
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from sqlalchemy.orm import Session
from pathlib import Path
import uvicorn
from app.database import Base, engine, get_db
from app.models import GameState, Store, Product, Inventory, Transaction
from app.engine import (
    STAGE_REQUIREMENTS,
    BRANCH_TEMPLATES,
    ensure_initialized,
    reset_full_game,
    reset_adaptation,
    purchase_stock,
    sell_stock,
    update_inventory_settings,
    withdraw_owner_money,
    upgrade_business_stage,
    open_new_branch,
    simulate_days,
    reconcile_ledger,
)

Base.metadata.create_all(bind=engine)

app = FastAPI(title="От ларька до торговой сети")
BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))



class TradeRequest(BaseModel):
    store_id: int
    product_sku: str
    quantity: int


class InventorySettingsRequest(BaseModel):
    inventory_id: int
    retail_price: float
    auto_enabled: bool
    reorder_threshold: int
    reorder_qty: int


class OwnerDrawRequest(BaseModel):
    amount: float


class SimulateRequest(BaseModel):
    days: int = 1


@app.get("/", response_class=HTMLResponse)
def index(request: Request, db: Session = Depends(get_db)):
    ensure_initialized(db)
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/state")
def api_state(
    store_id: int | None = Query(default=None),
    tx_type: str | None = Query(default=None),
    search: str | None = Query(default=None),
    limit: int = Query(default=100, ge=10, le=500),
    db: Session = Depends(get_db),
):
    state = ensure_initialized(db)
    stores = db.query(Store).order_by(Store.id.asc()).all()
    products = db.query(Product).order_by(Product.unlock_stage.asc(), Product.id.asc()).all()

    inv_query = db.query(Inventory).join(Store).join(Product)
    if store_id:
        inv_query = inv_query.filter(Inventory.store_id == store_id)
    inventories = inv_query.order_by(Inventory.store_id.asc(), Product.id.asc()).all()

    tx_query = db.query(Transaction)
    if store_id:
        tx_query = tx_query.filter(Transaction.store_id == store_id)
    if tx_type and tx_type != "ALL":
        tx_query = tx_query.filter(Transaction.tx_type == tx_type)
    if search and search.strip():
        q = f"%{search.strip()}%"
        tx_query = tx_query.filter(
            (Transaction.product_name.ilike(q))
            | (Transaction.store_name.ilike(q))
            | (Transaction.note.ilike(q))
            | (Transaction.product_sku.ilike(q))
        )

    total_tx_count = tx_query.count()
    transactions = tx_query.order_by(Transaction.id.desc()).limit(limit).all()

    operating_profit = round(
        state.total_revenue - state.total_purchase_cost - state.total_upgrade_cost, 2
    )
    total_stock_units = sum(i.quantity for i in db.query(Inventory).all())
    total_stock_value = round(
        sum(i.quantity * i.product.base_cost for i in db.query(Inventory).all()), 2
    )

    next_branch = None
    if state.stage >= 3 and (len(stores) - 1) < len(BRANCH_TEMPLATES):
        next_branch = BRANCH_TEMPLATES[len(stores) - 1]

    return {
        "game": {
            "day": state.day,
            "stage": state.stage,
            "stage_info": STAGE_REQUIREMENTS[state.stage],
            "initial_capital": state.initial_capital,
            "cash": state.cash,
            "owner_wallet": state.owner_wallet,
            "total_revenue": state.total_revenue,
            "total_purchase_cost": state.total_purchase_cost,
            "total_upgrade_cost": state.total_upgrade_cost,
            "operating_profit": operating_profit,
            "total_stock_units": total_stock_units,
            "total_stock_value": total_stock_value,
            "next_branch": next_branch,
        },
        "stores": [
            {
                "id": s.id,
                "name": s.name,
                "store_type": s.store_type,
                "district": s.district,
                "traffic_multiplier": s.traffic_multiplier,
            }
            for s in stores
        ],
        "products": [
            {
                "id": p.id,
                "sku": p.sku,
                "name": p.name,
                "category": p.category,
                "unlock_stage": p.unlock_stage,
                "base_cost": p.base_cost,
                "base_price": p.base_price,
                "base_demand": p.base_demand,
                "demand_multiplier": p.demand_multiplier,
                "demand_trend": p.demand_trend,
                "adaptation_note": p.adaptation_note,
            }
            for p in products
        ],
        "inventories": [
            {
                "id": i.id,
                "store_id": i.store_id,
                "store_name": i.store.name,
                "product_id": i.product_id,
                "sku": i.product.sku,
                "product_name": i.product.name,
                "category": i.product.category,
                "base_cost": i.product.base_cost,
                "base_price": i.product.base_price,
                "retail_price": i.retail_price,
                "quantity": i.quantity,
                "demand_multiplier": i.product.demand_multiplier,
                "demand_trend": i.product.demand_trend,
                "adaptation_note": i.product.adaptation_note,
                "auto_enabled": i.auto_enabled,
                "reorder_threshold": i.reorder_threshold,
                "reorder_qty": i.reorder_qty,
            }
            for i in inventories
        ],
        "transactions": {
            "total_count": total_tx_count,
            "items": [
                {
                    "id": t.id,
                    "day": t.day,
                    "tx_type": t.tx_type,
                    "store_name": t.store_name,
                    "product_sku": t.product_sku,
                    "product_name": t.product_name,
                    "quantity": t.quantity,
                    "unit_price": t.unit_price,
                    "amount": t.amount,
                    "stock_before": t.stock_before,
                    "stock_after": t.stock_after,
                    "cash_before": t.cash_before,
                    "cash_after": t.cash_after,
                    "note": t.note,
                }
                for t in transactions
            ],
        },
    }


@app.post("/api/purchase")
def api_purchase(payload: TradeRequest, db: Session = Depends(get_db)):
    try:
        return purchase_stock(db, payload.store_id, payload.product_sku, payload.quantity, is_auto=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/sell")
def api_sell(payload: TradeRequest, db: Session = Depends(get_db)):
    try:
        return sell_stock(db, payload.store_id, payload.product_sku, payload.quantity)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/inventory/settings")
def api_inventory_settings(payload: InventorySettingsRequest, db: Session = Depends(get_db)):
    try:
        return update_inventory_settings(
            db,
            payload.inventory_id,
            payload.retail_price,
            payload.auto_enabled,
            payload.reorder_threshold,
            payload.reorder_qty,
        )
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/owner/draw")
def api_owner_draw(payload: OwnerDrawRequest, db: Session = Depends(get_db)):
    try:
        return withdraw_owner_money(db, payload.amount)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/upgrade")
def api_upgrade(db: Session = Depends(get_db)):
    try:
        return upgrade_business_stage(db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/branch/open")
def api_open_branch(db: Session = Depends(get_db)):
    try:
        return open_new_branch(db)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/simulate")
def api_simulate(payload: SimulateRequest, db: Session = Depends(get_db)):
    try:
        return simulate_days(db, payload.days)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/reconcile")
def api_reconcile(db: Session = Depends(get_db)):
    return reconcile_ledger(db)


@app.post("/api/adaptation/reset")
def api_reset_adaptation(db: Session = Depends(get_db)):
    reset_adaptation(db)
    return {"ok": True, "message": "Параметры адаптации спроса сброшены до 1.00x (прошлые операции не изменены)."}


@app.post("/api/game/reset")
def api_reset_game(db: Session = Depends(get_db)):
    reset_full_game(db)
    return {"ok": True, "message": "Игра сброшена в начальное состояние ларька."}
if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
