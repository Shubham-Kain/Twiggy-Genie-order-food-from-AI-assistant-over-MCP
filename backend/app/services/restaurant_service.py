from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.database.models import Dish, Restaurant, User
from app.services.delivery_service import calculate_eta_minutes
from app.services.safety_service import (
    find_allergen_conflicts,
    is_dish_diet_compatible,
    sanitize_restaurant_description,
)


def search_restaurants(
    db: Session,
    user: User,
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    min_rating: float | None = None,
    max_price: int | None = None,
    max_eta_minutes: int | None = None,
    diet: str | None = None,
    spice_level_min: int | None = None,
    spice_level_max: int | None = None,
    include_closed: bool = False,
    limit: int = 20,
) -> list[dict]:
    target_city = city or user.city
    effective_diet = (diet or user.diet or "veg").lower()

    stmt = select(Restaurant).options(selectinload(Restaurant.dishes))
    if target_city:
        stmt = stmt.where(Restaurant.city.ilike(target_city))
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)
    if not include_closed:
        stmt = stmt.where(Restaurant.is_open.is_(True))

    restaurants = db.scalars(stmt).all()
    results: list[dict] = []

    q_lower = query.strip().lower() if query else None

    for r in restaurants:
        # Filter dishes for safety & query constraints
        matching_dishes: list[dict] = []
        name_matches_restaurant = bool(q_lower and (q_lower in r.name.lower() or q_lower in r.cuisine.lower()))

        for d in r.dishes:
            if not is_dish_diet_compatible(effective_diet, d):
                continue
            if find_allergen_conflicts(user.allergens, d.allergens):
                continue
            if max_price is not None and d.price > max_price:
                continue
            if spice_level_min is not None and d.spice_level < spice_level_min:
                continue
            if spice_level_max is not None and d.spice_level > spice_level_max:
                continue
            if q_lower and not name_matches_restaurant and q_lower not in d.name.lower():
                continue

            dist_km, travel_mins, eta_mins = calculate_eta_minutes(
                user.latitude, user.longitude, r.latitude, r.longitude, d.prep_minutes
            )
            if max_eta_minutes is not None and eta_mins > max_eta_minutes:
                continue

            matching_dishes.append(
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

        if not matching_dishes:
            continue

        matching_dishes.sort(key=lambda x: (-x["rating"], x["price"]))
        best_eta = min(d["estimated_delivery_minutes"] for d in matching_dishes)
        dist_km, travel_mins, _ = calculate_eta_minutes(
            user.latitude, user.longitude, r.latitude, r.longitude, 0
        )

        results.append(
            {
                "id": r.id,
                "name": r.name,
                "city": r.city,
                "cuisine": r.cuisine,
                "description": sanitize_restaurant_description(r.description),
                "latitude": r.latitude,
                "longitude": r.longitude,
                "rating": r.rating,
                "open_hours": r.open_hours,
                "is_open": r.is_open,
                "price_band": r.price_band,
                "distance_km": dist_km,
                "estimated_travel_minutes": travel_mins,
                "estimated_delivery_minutes": best_eta,
                "matching_dishes": matching_dishes[:10],
            }
        )

    results.sort(key=lambda x: (-x["rating"], x["estimated_delivery_minutes"]))
    return results[:limit]


def get_restaurant_by_id(db: Session, restaurant_id: str, user: User | None = None) -> dict:
    r = db.get(Restaurant, restaurant_id)
    if r is None:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found.")

    dist_km = None
    travel_mins = None
    if user is not None:
        dist_km, travel_mins, _ = calculate_eta_minutes(
            user.latitude, user.longitude, r.latitude, r.longitude, 0
        )

    return {
        "id": r.id,
        "name": r.name,
        "city": r.city,
        "cuisine": r.cuisine,
        "description": sanitize_restaurant_description(r.description),
        "latitude": r.latitude,
        "longitude": r.longitude,
        "rating": r.rating,
        "open_hours": r.open_hours,
        "is_open": r.is_open,
        "price_band": r.price_band,
        "distance_km": dist_km,
        "estimated_travel_minutes": travel_mins,
    }
