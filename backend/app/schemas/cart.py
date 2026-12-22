from pydantic import BaseModel, Field


class AddCartItemRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=50)


class UpdateCartItemRequest(BaseModel):
    quantity: int = Field(..., ge=0, le=50)


class CartItemOut(BaseModel):
    id: str
    dish_id: str
    dish_name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    unit_price: int
    quantity: int
    subtotal: int
    prep_minutes: int


class CartOut(BaseModel):
    id: str
    user_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    restaurant_is_open: bool | None = None
    version: int
    items: list[CartItemOut]
    subtotal: int
    total: int
    estimated_delivery_minutes: int | None = None
    requires_high_value_approval: bool = False
