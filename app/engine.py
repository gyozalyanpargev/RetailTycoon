import random
from sqlalchemy.orm import Session
from app.models import GameState, Store, Product, Inventory, Transaction

INITIAL_CAPITAL = 15000.0

CATALOG = [
    {"sku": "WTR-01", "name": "Вода питьевая 0.5л", "category": "Напитки", "unlock_stage": 1, "cost": 25.0, "price": 55.0, "demand": 8.0, "start_qty": 20},
    {"sku": "COF-02", "name": "Кофе 3-в-1 стакан", "category": "Напитки", "unlock_stage": 1, "cost": 35.0, "price": 80.0, "demand": 6.5, "start_qty": 15},
    {"sku": "SNK-03", "name": "Сэндвич с курицей", "category": "Перекус", "unlock_stage": 1, "cost": 75.0, "price": 150.0, "demand": 5.0, "start_qty": 10},
    {"sku": "CHC-04", "name": "Шоколадный батончик", "category": "Сладости", "unlock_stage": 1, "cost": 30.0, "price": 65.0, "demand": 7.0, "start_qty": 18},
    {"sku": "MLK-05", "name": "Молоко 3.2% 1л", "category": "Молочное", "unlock_stage": 2, "cost": 55.0, "price": 105.0, "demand": 6.0, "start_qty": 12},
    {"sku": "BRD-06", "name": "Хлеб зерновой", "category": "Выпечка", "unlock_stage": 2, "cost": 30.0, "price": 62.0, "demand": 7.5, "start_qty": 14},
    {"sku": "JCE-07", "name": "Сок апельсиновый 1л", "category": "Напитки", "unlock_stage": 2, "cost": 65.0, "price": 130.0, "demand": 4.5, "start_qty": 10},
    {"sku": "CHE-08", "name": "Сыр Гауда 200г", "category": "Гастрономия", "unlock_stage": 3, "cost": 140.0, "price": 270.0, "demand": 4.0, "start_qty": 8},
    {"sku": "TEA-09", "name": "Чай листовой премиум", "category": "Бакалея", "unlock_stage": 3, "cost": 120.0, "price": 240.0, "demand": 3.5, "start_qty": 8},
]

STAGE_REQUIREMENTS = {
    1: {
        "name": "Этап 1: Ларёк у дома",
        "next_stage": 2,
        "next_name": "Этап 2: Минимаркет «Свежий»",
        "upgrade_cost": 12000.0,
        "min_revenue": 18000.0,
        "description": "Расширение площади, +3 категории товаров (молочное, выпечка, соки), рост потока покупателей на +45% и доступ к массовой симуляции 7/30 дней.",
    },
    2: {
        "name": "Этап 2: Минимаркет",
        "next_stage": 3,
        "next_name": "Этап 3: Торговая сеть (Филиалы)",
        "upgrade_cost": 35000.0,
        "min_revenue": 65000.0,
        "description": "Выход на уровень сети: открытие новых магазинов в других районах, премиальный ассортимент и единое управление сетью.",
    },
    3: {
        "name": "Этап 3: Торговая сеть",
        "next_stage": None,
        "next_name": "Максимальный уровень сети достигнут",
        "upgrade_cost": 0.0,
        "min_revenue": 0.0,
        "description": "Вы управляете полноценной торговой сетью. Открывайте новые филиалы в перспективных районах и масштабируйте прибыль.",
    },
}

BRANCH_TEMPLATES = [
    {"name": "Филиал №2 — «Центральный»", "district": "Центр города", "traffic": 1.35, "cost": 25000.0},
    {"name": "Филиал №3 — «Университетский»", "district": "Студгородок", "traffic": 1.50, "cost": 32000.0},
    {"name": "Филиал №4 — «Вокзальный»", "district": "Транспортный узел", "traffic": 1.65, "cost": 40000.0},
]


def _round2(val: float) -> float:
    return round(float(val), 2)


def ensure_initialized(db: Session) -> GameState:
    state = db.query(GameState).first()
    if state:
        return state

    state = GameState(
        day=1, stage=1, initial_capital=INITIAL_CAPITAL, cash=INITIAL_CAPITAL,
        owner_wallet=0.0, total_revenue=0.0, total_purchase_cost=0.0, total_upgrade_cost=0.0,
    )
    db.add(state)
    db.flush()

    store = Store(
        name="Ларёк №1 — «У остановки»", store_type="Ларёк",
        district="Спальный район", traffic_multiplier=1.0, is_active=True,
    )
    db.add(store)
    db.flush()

    db.add(Transaction(
        day=1, tx_type="INIT", store_id=store.id, store_name=store.name,
        product_sku=None, product_name="Стартовый капитал бизнеса",
        quantity=0, unit_price=0.0, amount=INITIAL_CAPITAL,
        stock_before=None, stock_after=None, cash_before=0.0, cash_after=INITIAL_CAPITAL,
        note="Открытие ларька и внесение стартового капитала",
    ))

    for item in CATALOG:
        prod = Product(
            sku=item["sku"], name=item["name"], category=item["category"],
            unlock_stage=item["unlock_stage"], base_cost=item["cost"],
            base_price=item["price"], base_demand=item["demand"],
            demand_multiplier=1.0, demand_trend="stable", adaptation_note="Базовый спрос (1.00x)",
        )
        db.add(prod)
        db.flush()

        if item["unlock_stage"] == 1:
            db.add(Inventory(
                store_id=store.id, product_id=prod.id, quantity=item["start_qty"],
                retail_price=item["price"], auto_enabled=False, reorder_threshold=5, reorder_qty=15,
            ))
            db.add(Transaction(
                day=1, tx_type="INIT_STOCK", store_id=store.id, store_name=store.name,
                product_sku=prod.sku, product_name=prod.name, quantity=item["start_qty"],
                unit_price=0.0, amount=0.0, stock_before=0, stock_after=item["start_qty"],
                cash_before=state.cash, cash_after=state.cash,
                note="Стартовый товарный запас при открытии ларька",
            ))

    db.commit()
    db.refresh(state)
    return state


def reset_full_game(db: Session) -> GameState:
    db.query(Transaction).delete()
    db.query(Inventory).delete()
    db.query(Product).delete()
    db.query(Store).delete()
    db.query(GameState).delete()
    db.commit()
    return ensure_initialized(db)


def reset_adaptation(db: Session) -> None:
    for p in db.query(Product).all():
        p.demand_multiplier = 1.0
        p.demand_trend = "stable"
        p.adaptation_note = "Параметры адаптации сброшены до 1.00x"
    for inv in db.query(Inventory).all():
        inv.recent_sold = 0
        inv.recent_missed = 0
    db.commit()


def purchase_stock(db: Session, store_id: int, product_sku: str, quantity: int, is_auto: bool = False) -> dict:
    if quantity <= 0:
        raise ValueError("Количество закупки должно быть больше 0.")
    state = ensure_initialized(db)
    store = db.query(Store).filter(Store.id == store_id).first()
    if not store:
        raise ValueError("Магазин не найден.")
    product = db.query(Product).filter(Product.sku == product_sku).first()
    if not product:
        raise ValueError("Товар не найден.")
    inv = db.query(Inventory).filter(Inventory.store_id == store.id, Inventory.product_id == product.id).first()
    if not inv:
        raise ValueError("Этот товар ещё не открыт для данного магазина.")

    total_cost = _round2(product.base_cost * quantity)
    cash_before = _round2(state.cash)
    stock_before = inv.quantity

    if cash_before < total_cost:
        reason = f"Не хватает денег на заказ «{product.name}» ({quantity} шт.): нужно {total_cost:.2f} ₽, в кассе {cash_before:.2f} ₽."
        if is_auto:
            db.add(Transaction(
                day=state.day, tx_type="AUTO_REJECTED", store_id=store.id, store_name=store.name,
                product_sku=product.sku, product_name=product.name, quantity=quantity,
                unit_price=product.base_cost, amount=0.0, stock_before=stock_before,
                stock_after=stock_before, cash_before=cash_before, cash_after=cash_before,
                note=f"[АВТО: ОТКЛОНЕНО] {reason}",
            ))
            db.commit()
            return {"ok": False, "auto_rejected": True, "message": reason}
        raise ValueError(reason)

    state.cash = _round2(cash_before - total_cost)
    state.total_purchase_cost = _round2(state.total_purchase_cost + total_cost)
    inv.quantity = stock_before + quantity
    tx_type = "AUTO_PURCHASE" if is_auto else "PURCHASE"
    note = f"[АВТОЗАКАЗ] Остаток {stock_before} < порога {inv.reorder_threshold}: закуплено {quantity} шт." if is_auto else f"Ручная поставка (+{quantity} шт.)"

    db.add(Transaction(
        day=state.day, tx_type=tx_type, store_id=store.id, store_name=store.name,
        product_sku=product.sku, product_name=product.name, quantity=quantity,
        unit_price=product.base_cost, amount=-total_cost, stock_before=stock_before,
        stock_after=inv.quantity, cash_before=cash_before, cash_after=state.cash, note=note,
    ))
    db.commit()
    return {"ok": True, "message": f"Закуплено {quantity} шт. «{product.name}» на {total_cost:.2f} ₽."}
def sell_stock(db: Session, store_id: int, product_sku: str, quantity: int, note_prefix: str = "Покупка клиента") -> dict:
    if quantity <= 0:
        raise ValueError("Количество продажи должно быть больше 0.")
    state = ensure_initialized(db)
    store = db.query(Store).filter(Store.id == store_id).first()
    if not store:
        raise ValueError("Магазин не найден.")
    product = db.query(Product).filter(Product.sku == product_sku).first()
    if not product:
        raise ValueError("Товар не найден.")
    inv = db.query(Inventory).filter(Inventory.store_id == store.id, Inventory.product_id == product.id).first()
    if not inv:
        raise ValueError("Товар отсутствует в ассортименте магазина.")
    if inv.quantity <= 0:
        raise ValueError(f"Нельзя продать «{product.name}»: остаток 0 шт. Сначала примите поставку.")
    if inv.quantity < quantity:
        raise ValueError(f"Недостаточно остатка «{product.name}»: запрошено {quantity} шт., на полке {inv.quantity} шт.")

    stock_before = inv.quantity
    cash_before = _round2(state.cash)
    revenue = _round2(inv.retail_price * quantity)
    inv.quantity = stock_before - quantity
    inv.recent_sold += quantity
    state.cash = _round2(cash_before + revenue)
    state.total_revenue = _round2(state.total_revenue + revenue)

    db.add(Transaction(
        day=state.day, tx_type="SALE", store_id=store.id, store_name=store.name,
        product_sku=product.sku, product_name=product.name, quantity=quantity,
        unit_price=inv.retail_price, amount=revenue, stock_before=stock_before,
        stock_after=inv.quantity, cash_before=cash_before, cash_after=state.cash,
        note=f"{note_prefix}: продано {quantity} шт. по {inv.retail_price:.2f} ₽",
    ))
    db.commit()
    return {"ok": True, "message": f"Продано {quantity} шт. «{product.name}» на +{revenue:.2f} ₽."}


def update_inventory_settings(db: Session, inventory_id: int, retail_price: float, auto_enabled: bool, reorder_threshold: int, reorder_qty: int) -> dict:
    inv = db.query(Inventory).filter(Inventory.id == inventory_id).first()
    if not inv:
        raise ValueError("Позиция товара не найдена.")
    if retail_price <= 0:
        raise ValueError("Розничная цена должна быть больше 0.")
    if reorder_threshold < 0 or reorder_qty <= 0:
        raise ValueError("Некорректные параметры автозаказа.")
    inv.retail_price = _round2(retail_price)
    inv.auto_enabled = auto_enabled
    inv.reorder_threshold = reorder_threshold
    inv.reorder_qty = reorder_qty
    db.commit()
    return {"ok": True, "message": "Цена и правило автоматизации сохранены."}


def withdraw_owner_money(db: Session, amount: float) -> dict:
    if amount <= 0:
        raise ValueError("Сумма вывода должна быть больше 0.")
    state = ensure_initialized(db)
    cash_before = _round2(state.cash)
    if cash_before < amount:
        raise ValueError(f"Недостаточно средств в кассе: запрошено {amount:.2f} ₽, доступно {cash_before:.2f} ₽.")
    amount = _round2(amount)
    state.cash = _round2(cash_before - amount)
    state.owner_wallet = _round2(state.owner_wallet + amount)
    db.add(Transaction(
        day=state.day, tx_type="OWNER_DRAW", store_id=None, store_name="Центральная касса",
        product_sku=None, product_name="Вывод прибыли владельцу", quantity=1,
        unit_price=amount, amount=-amount, stock_before=None, stock_after=None,
        cash_before=cash_before, cash_after=state.cash,
        note=f"Игрок забрал {amount:.2f} ₽ в личный кошелёк",
    ))
    db.commit()
    return {"ok": True, "message": f"Вы перевели {amount:.2f} ₽ в личный кошелёк."}


def upgrade_business_stage(db: Session) -> dict:
    state = ensure_initialized(db)
    req = STAGE_REQUIREMENTS[state.stage]
    next_stage = req["next_stage"]
    if not next_stage:
        raise ValueError("Максимальный этап уже достигнут.")
    cost, min_rev = req["upgrade_cost"], req["min_revenue"]
    if state.total_revenue < min_rev:
        raise ValueError(f"Нужна выручка от {min_rev:.0f} ₽ (сейчас {state.total_revenue:.0f} ₽).")
    if state.cash < cost:
        raise ValueError(f"Недостаточно денег в кассе: нужно {cost:.0f} ₽, в кассе {state.cash:.2f} ₽.")

    cash_before = _round2(state.cash)
    state.cash = _round2(cash_before - cost)
    state.total_upgrade_cost = _round2(state.total_upgrade_cost + cost)
    state.stage = next_stage

    stores = db.query(Store).all()
    primary = stores[0]
    if next_stage == 2:
        primary.name, primary.store_type, primary.traffic_multiplier = "Минимаркет №1 — «Свежий»", "Минимаркет", 1.45
    elif next_stage == 3:
        primary.name, primary.store_type, primary.traffic_multiplier = "Супермаркет №1 — «Флагман»", "Супермаркет", 1.75

    new_products = db.query(Product).filter(Product.unlock_stage <= next_stage).all()
    for store in stores:
        existing_ids = {i.product_id for i in store.inventories}
        for prod in new_products:
            if prod.id not in existing_ids:
                db.add(Inventory(store_id=store.id, product_id=prod.id, quantity=6, retail_price=prod.base_price))
                db.add(Transaction(
                    day=state.day, tx_type="INIT_STOCK", store_id=store.id, store_name=store.name,
                    product_sku=prod.sku, product_name=prod.name, quantity=6, unit_price=0.0, amount=0.0,
                    stock_before=0, stock_after=6, cash_before=state.cash, cash_after=state.cash,
                    note=f"Выкладка нового товара на этапе {next_stage}",
                ))
    db.add(Transaction(
        day=state.day, tx_type="UPGRADE", store_id=primary.id, store_name=primary.name,
        product_sku=None, product_name=req["next_name"], quantity=1, unit_price=cost, amount=-cost,
        stock_before=None, stock_after=None, cash_before=cash_before, cash_after=state.cash,
        note=f"Расширение бизнеса: {req['next_name']}",
    ))
    db.commit()
    return {"ok": True, "message": f"Открыт {req['next_name']}!"}


def open_new_branch(db: Session) -> dict:
    state = ensure_initialized(db)
    if state.stage < 3:
        raise ValueError("Открытие филиалов доступно только на Этапе 3.")
    idx = db.query(Store).count() - 1
    if idx >= len(BRANCH_TEMPLATES):
        raise ValueError("Все доступные филиалы уже открыты!")
    tpl = BRANCH_TEMPLATES[idx]
    cost = tpl["cost"]
    if state.cash < cost:
        raise ValueError(f"Нужно {cost:.0f} ₽, в кассе {state.cash:.2f} ₽.")
    cash_before = _round2(state.cash)
    state.cash = _round2(cash_before - cost)
    state.total_upgrade_cost = _round2(state.total_upgrade_cost + cost)
    branch = Store(name=tpl["name"], store_type="Магазин сети", district=tpl["district"], traffic_multiplier=tpl["traffic"])
    db.add(branch)
    db.flush()
    for prod in db.query(Product).all():
        db.add(Inventory(store_id=branch.id, product_id=prod.id, quantity=8, retail_price=prod.base_price, auto_enabled=True))
        db.add(Transaction(
            day=state.day, tx_type="INIT_STOCK", store_id=branch.id, store_name=branch.name,
            product_sku=prod.sku, product_name=prod.name, quantity=8, unit_price=0.0, amount=0.0,
            stock_before=0, stock_after=8, cash_before=state.cash, cash_after=state.cash,
            note="Стартовый запас филиала",
        ))
    db.add(Transaction(
        day=state.day, tx_type="UPGRADE", store_id=branch.id, store_name=branch.name,
        product_sku=None, product_name=tpl["name"], quantity=1, unit_price=cost, amount=-cost,
        stock_before=None, stock_after=None, cash_before=cash_before, cash_after=state.cash,
        note=f"Открытие филиала ({tpl['district']})",
    ))
    db.commit()
    return {"ok": True, "message": f"Открыт {tpl['name']}!"}


def _adapt_demand_from_history(db: Session) -> list[str]:
    notes = []
    for prod in db.query(Product).all():
        invs = db.query(Inventory).filter(Inventory.product_id == prod.id).all()
        if not invs:
            continue
        sold = sum(i.recent_sold for i in invs)
        missed = sum(i.recent_missed for i in invs)
        ratio = sum(i.retail_price / prod.base_price for i in invs) / len(invs)
        old_m, new_m = prod.demand_multiplier, prod.demand_multiplier
        if ratio > 1.35:
            new_m = max(0.45, round(old_m - 0.08, 2))
            prod.demand_trend, prod.adaptation_note = "down", f"Высокая наценка → спрос {new_m:.2f}x"
        elif missed > 0 and sold >= missed:
            new_m = min(1.80, round(old_m + 0.07, 2))
            prod.demand_trend, prod.adaptation_note = "up", f"Дефицит ({missed} упущ.) → спрос {new_m:.2f}x"
        elif sold >= max(4, int(prod.base_demand * len(invs) * 0.7)):
            new_m = min(1.80, round(old_m + 0.05, 2))
            prod.demand_trend, prod.adaptation_note = "up", f"Высокие продажи ({sold} шт.) → спрос {new_m:.2f}x"
        elif sold == 0:
            new_m = max(0.45, round(old_m - 0.05, 2))
            prod.demand_trend, prod.adaptation_note = "down", f"Нулевые продажи → спрос {new_m:.2f}x"
        else:
            prod.demand_trend, prod.adaptation_note = "stable", f"Спрос сбалансирован ({new_m:.2f}x)"
        prod.demand_multiplier = new_m
        if new_m != old_m:
            notes.append(f"{prod.name}: {old_m:.2f}x → {new_m:.2f}x")
        for i in invs:
            i.recent_sold, i.recent_missed = 0, 0
    return notes


def simulate_days(db: Session, days: int = 1) -> dict:
    if days < 1 or days > 60:
        raise ValueError("Можно симулировать от 1 до 60 дней.")
    state = ensure_initialized(db)
    sales_cnt, units_cnt, auto_ok, auto_rej, adapt = 0, 0, 0, 0, []
    for _ in range(days):
        for store in db.query(Store).filter(Store.is_active == True).all():
            for inv in db.query(Inventory).filter(Inventory.store_id == store.id).all():
                prod = inv.product
                p_fac = max(0.35, min(1.30, prod.base_price / inv.retail_price))
                exp = prod.base_demand * store.traffic_multiplier * prod.demand_multiplier * p_fac
                wanted = max(0, int(round(random.gauss(exp, max(1.0, exp * 0.25)))))
                if wanted > 0:
                    sold = min(inv.quantity, wanted)
                    inv.recent_missed += (wanted - sold)
                    if sold > 0:
                        sell_stock(db, store.id, prod.sku, sold, note_prefix=f"День {state.day}: поток")
                        sales_cnt += 1
                        units_cnt += sold
                db.refresh(inv)
                if inv.auto_enabled and inv.quantity < inv.reorder_threshold:
                    res = purchase_stock(db, store.id, prod.sku, inv.reorder_qty, is_auto=True)
                    if res.get("ok"):
                        auto_ok += 1
                    elif res.get("auto_rejected"):
                        auto_rej += 1
        d_ad = _adapt_demand_from_history(db)
        if d_ad:
            adapt = d_ad
        state.day += 1
        db.commit()
    return {
        "ok": True, "days_simulated": days, "current_day": state.day,
        "sales_transactions": sales_cnt, "units_sold": units_cnt,
        "auto_triggered": auto_ok, "auto_rejected": auto_rej, "adaptation_updates": adapt,
        "message": f"Прошло дней: {days} (день {state.day}). Продано {units_cnt} ед., автозаказов: {auto_ok} (отклонено: {auto_rej}).",
    }


def reconcile_ledger(db: Session) -> dict:
    state = ensure_initialized(db)
    txs = db.query(Transaction).order_by(Transaction.id.asc()).all()
    c_cash = c_rev = c_pur = c_upg = c_draw = 0.0
    stock_map: dict[tuple[int, str], int] = {}
    for tx in txs:
        c_cash = _round2(c_cash + tx.amount)
        if tx.tx_type == "SALE":
            c_rev = _round2(c_rev + tx.amount)
            stock_map[(tx.store_id, tx.product_sku)] = stock_map.get((tx.store_id, tx.product_sku), 0) - tx.quantity
        elif tx.tx_type in ("PURCHASE", "AUTO_PURCHASE"):
            c_pur = _round2(c_pur + abs(tx.amount))
            stock_map[(tx.store_id, tx.product_sku)] = stock_map.get((tx.store_id, tx.product_sku), 0) + tx.quantity
        elif tx.tx_type == "INIT_STOCK":
            stock_map[(tx.store_id, tx.product_sku)] = stock_map.get((tx.store_id, tx.product_sku), 0) + tx.quantity
        elif tx.tx_type == "UPGRADE":
            c_upg = _round2(c_upg + abs(tx.amount))
        elif tx.tx_type == "OWNER_DRAW":
            c_draw = _round2(c_draw + abs(tx.amount))
    cash_diff = _round2(state.cash - c_cash)
    mismatches = [
        f"{i.store.name}/{i.product.name}: {i.quantity} != {stock_map.get((i.store_id, i.product.sku), 0)}"
        for i in db.query(Inventory).all()
        if i.quantity != stock_map.get((i.store_id, i.product.sku), 0)
    ]
    return {
        "balanced": abs(cash_diff) < 0.01 and not mismatches,
        "transactions_checked": len(txs), "initial_capital": _round2(state.initial_capital),
        "calc_revenue": c_rev, "calc_purchases": c_pur, "calc_upgrades": c_upg,
        "operating_profit": _round2(c_rev - c_pur - c_upg), "calc_owner_draw": c_draw,
        "expected_cash": c_cash, "actual_cash": _round2(state.cash), "cash_diff": cash_diff,
        "stock_mismatches": mismatches,
        "formula": f"Старт ({state.initial_capital:.2f} ₽) + Выручка ({c_rev:.2f} ₽) - Закупки ({c_pur:.2f} ₽) - Развитие ({c_upg:.2f} ₽) - Вывод ({c_draw:.2f} ₽) = {c_cash:.2f} ₽",
    }
