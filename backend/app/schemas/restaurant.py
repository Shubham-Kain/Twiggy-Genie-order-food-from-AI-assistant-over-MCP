from pydantic import BaseModel


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    estimated_delivery_minutes: int | None = None

    model_config = {"from_attributes": True}


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    description: str
    latitude: float
    longitude: float
    rating: float
    open_hours: str
    is_open: bool
    price_band: int
    distance_km: float | None = None
    estimated_travel_minutes: int | None = None
    estimated_delivery_minutes: int | None = None
    matching_dishes: list[DishOut] = []

    model_config = {"from_attributes": True}
