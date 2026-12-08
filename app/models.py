from datetime import datetime
from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.database import Base


class GameState(Base):
    __tablename__ = "game_state"

    id = Column(Integer, primary_key=True, index=True)
    day = Column(Integer, default=1, nullable=False)
    stage = Column(Integer, default=1, nullable=False)  # 1: Ларёк, 2: Минимаркет, 3: Торговая сеть
    initial_capital = Column(Float, default=15000.0, nullable=False)
    cash = Column(Float, default=15000.0, nullable=False)
    owner_wallet = Column(Float, default=0.0, nullable=False)
    total_revenue = Column(Float, default=0.0, nullable=False)
    total_purchase_cost = Column(Float, default=0.0, nullable=False)
    total_upgrade_cost = Column(Float, default=0.0, nullable=False)


class Store(Base):
    __tablename__ = "stores"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    store_type = Column(String, nullable=False)  # Ларёк / Минимаркет / Супермаркет
    district = Column(String, nullable=False)
    traffic_multiplier = Column(Float, default=1.0, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    inventories = relationship("Inventory", back_populates="store", cascade="all, delete-orphan")


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True)
    sku = Column(String, unique=True, index=True, nullable=False)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)
    unlock_stage = Column(Integer, default=1, nullable=False)
    base_cost = Column(Float, nullable=False)
    base_price = Column(Float, nullable=False)
    base_demand = Column(Float, nullable=False)
    demand_multiplier = Column(Float, default=1.0, nullable=False)
    demand_trend = Column(String, default="stable", nullable=False)  # up / down / stable
    adaptation_note = Column(String, default="Базовый спрос (1.00x)", nullable=False)


class Inventory(Base):
    __tablename__ = "inventories"

    id = Column(Integer, primary_key=True, index=True)
    store_id = Column(Integer, ForeignKey("stores.id"), nullable=False)
    product_id = Column(Integer, ForeignKey("products.id"), nullable=False)
    quantity = Column(Integer, default=0, nullable=False)
    retail_price = Column(Float, nullable=False)

    # Правило автоматизации для данного товара в конкретном магазине
    auto_enabled = Column(Boolean, default=False, nullable=False)
    reorder_threshold = Column(Integer, default=5, nullable=False)
    reorder_qty = Column(Integer, default=15, nullable=False)

    # Накопленная статистика продаж и дефицита для адаптации спроса
    recent_sold = Column(Integer, default=0, nullable=False)
    recent_missed = Column(Integer, default=0, nullable=False)

    store = relationship("Store", back_populates="inventories")
    product = relationship("Product")


class Transaction(Base):
    __tablename__ = "transactions"

    id = Column(Integer, primary_key=True, index=True)
    day = Column(Integer, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    tx_type = Column(String, nullable=False)  # SALE, PURCHASE, AUTO_PURCHASE, AUTO_REJECTED, OWNER_DRAW, UPGRADE, INIT
    store_id = Column(Integer, ForeignKey("stores.id"), nullable=True)
    store_name = Column(String, nullable=False)
    product_sku = Column(String, nullable=True)
    product_name = Column(String, nullable=False)
    quantity = Column(Integer, default=0, nullable=False)
    unit_price = Column(Float, default=0.0, nullable=False)
    amount = Column(Float, default=0.0, nullable=False)  # Изменение кассы (+/-)
    stock_before = Column(Integer, nullable=True)
    stock_after = Column(Integer, nullable=True)
    cash_before = Column(Float, nullable=False)
    cash_after = Column(Float, nullable=False)
    note = Column(String, nullable=False)
