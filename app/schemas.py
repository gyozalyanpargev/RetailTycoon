from pydantic import BaseModel, Field


class TradeRequest(BaseModel):
    store_id: int
    product_sku: str
    quantity: int = Field(..., gt=0, description="Количество единиц товара")


class InventorySettingsRequest(BaseModel):
    inventory_id: int
    retail_price: float = Field(..., gt=0)
    auto_enabled: bool
    reorder_threshold: int = Field(..., ge=0)
    reorder_qty: int = Field(..., gt=0)


class OwnerDrawRequest(BaseModel):
    amount: float = Field(..., gt=0)


class SimulateRequest(BaseModel):
    days: int = Field(default=1, ge=1, le=60)
