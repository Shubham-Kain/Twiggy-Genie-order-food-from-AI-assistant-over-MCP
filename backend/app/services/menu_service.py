from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.database.models import Dish, Restaurant, User
from app.services.delivery_service import calculate_eta_minutes
from app.services.safety_service import (
    find_allergen_conflicts,
    is_dish_diet_compatible,
    sanitize_restaurant_description,
)


def get_restaurant_menu(
    db: Session,
    restaurant_id: str,
    user: User,
    filter_for_user: bool = True,
    max_price: int | None = None,
    spice_level_min: int | None = None,
    spice_level_max: int | None = None,
) -> dict:
    restaurant = db.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")

    dishes = db.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
    ).all()

    items: list[dict] = []
    for d in dishes:
        if filter_for_user:
            if not is_dish_diet_compatible(user.diet, d):
                continue
            if find_allergen_conflicts(user.allergens, d.allergens):
                continue
        if max_price is not None and d.price > max_price:
            continue
        if spice_level_min is not None and d.spice_level < spice_level_min:
            continue
        if spice_level_max is not None and d.spice_level > spice_level_max:
            continue

        _, _, eta_mins = calculate_eta_minutes(
            user.latitude, user.longitude, restaurant.latitude, restaurant.longitude, d.prep_minutes
        )
        items.append(
            {
                "id": d.id,
                "restaurant_id": d.restaurant_id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": list(d.allergens or []),
                "price": d.price,
                "prep_minutes": d.prep_minutes,
                "rating": d.rating,
                "estimated_delivery_minutes": eta_mins,
            }
        )

    return {
        "restaurant": {
            "id": restaurant.id,
            "name": restaurant.name,
            "city": restaurant.city,
            "cuisine": restaurant.cuisine,
            "description": sanitize_restaurant_description(restaurant.description),
            "rating": restaurant.rating,
            "open_hours": restaurant.open_hours,
            "is_open": restaurant.is_open,
            "price_band": restaurant.price_band,
        },
        "dishes": items,
        "total_dishes": len(items),
    }
