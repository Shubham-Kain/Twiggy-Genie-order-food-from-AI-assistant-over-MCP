from datetime import datetime
import httpx
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.services.restaurant_service import search_restaurants

router = APIRouter(prefix="/api/suggestions", tags=["suggestions"])


async def _fetch_weather(lat: float, lng: float) -> dict:
    try:
        async with httpx.AsyncClient(timeout=2.5) as client:
            r = await client.get(
                "https://api.open-meteo.com/v1/forecast",
                params={"latitude": lat, "longitude": lng, "current_weather": "true"},
            )
            if r.status_code == 200:
                cw = r.json().get("current_weather", {})
                temp = cw.get("temperature")
                code = cw.get("weathercode", 0)
                is_rainy = code in {51, 53, 55, 61, 63, 65, 80, 81, 82, 95}
                return {
                    "temperature_c": temp,
                    "condition": "Rainy" if is_rainy else ("Cool" if temp is not None and temp < 22 else "Warm"),
                    "is_rainy": is_rainy,
                }
    except Exception:
        pass
    return {"temperature_c": None, "condition": "Pleasant", "is_rainy": False}


def _time_of_day_context(hour: int) -> tuple[str, str, int | None]:
    if 6 <= hour < 11:
        return "Morning", "Light South Indian & breakfast picks", None
    if 11 <= hour < 16:
        return "Afternoon Lunch", "Quick, satisfying lunch combos", None
    if 16 <= hour < 19:
        return "Evening Cravings", "Crispy chaat, snacks & tea-time bites", 4
    if 19 <= hour < 23:
        return "Dinner", "Hearty dinner favourites", None
    return "Late Night", "Fast-prep late-night cravings", None


@router.get("")
async def get_contextual_suggestions(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    hour = datetime.now().hour
    period, time_label, spice_min = _time_of_day_context(hour)
    weather = await _fetch_weather(user.latitude, user.longitude)

    if weather["is_rainy"]:
        headline = f"Rainy {period.lower()} in {user.city} — warm, spicy comfort picks"
        spice_min = 3
    elif weather["temperature_c"] is not None:
        headline = f"{period} in {user.city} ({weather['temperature_c']}°C, {weather['condition']}) — {time_label}"
    else:
        headline = f"{period} in {user.city} — {time_label}"

    restaurants = search_restaurants(
        db=db,
        user=user,
        city=user.city,
        max_price=user.default_budget,
        spice_level_min=spice_min,
        limit=4,
    )

    picks = []
    for r in restaurants:
        if r["matching_dishes"]:
            d = r["matching_dishes"][0]
            picks.append(
                {
                    "restaurant_id": r["id"],
                    "restaurant_name": r["name"],
                    "dish_id": d["id"],
                    "dish_name": d["name"],
                    "price": d["price"],
                    "eta_minutes": d["estimated_delivery_minutes"],
                    "prompt": f"Order {d['name']} from {r['name']}",
                }
            )

    return {
        "period": period,
        "weather": weather,
        "headline": headline,
        "picks": picks[:4],
    }
