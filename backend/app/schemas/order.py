from datetime import datetime
from pydantic import BaseModel, Field


class PreviewOrderRequest(BaseModel):
    high_value_approval_id: str | None = None


class PreviewOrderResponse(BaseModel):
    confirmation_id: str
    cart_id: str
    cart_version: int
    restaurant_id: str
    restaurant_name: str
    items: list[dict]
    subtotal: int
    total: int
    estimated_delivery_minutes: int
    delivery_address: str
    expires_at: datetime
    requires_high_value_approval: bool = False
    high_value_approved: bool = True


class ApproveHighValueRequest(BaseModel):
    cart_id: str | None = None


class ApproveHighValueResponse(BaseModel):
    high_value_approval_id: str
    cart_id: str
    cart_version: int
    amount: int
    expires_at: datetime


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=4, max_length=64)


class OrderItemOut(BaseModel):
    id: str
    dish_id: str
    dish_name_snapshot: str
    unit_price_snapshot: int
    quantity: int
    subtotal: int

    model_config = {"from_attributes": True}


class OrderOut(BaseModel):
    id: str
    user_id: str
    restaurant_id: str
    restaurant_name: str | None = None
    status: str
    subtotal: int
    total: int
    estimated_delivery_minutes: int
    delivery_address: str
    created_at: datetime
    updated_at: datetime
    delivered_at: datetime | None = None
    items: list[OrderItemOut] = []

    model_config = {"from_attributes": True}
