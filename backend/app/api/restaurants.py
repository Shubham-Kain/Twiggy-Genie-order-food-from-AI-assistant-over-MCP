from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.services.menu_service import get_restaurant_menu
from app.services.restaurant_service import get_restaurant_by_id, search_restaurants

router = APIRouter(prefix="/api/restaurants", tags=["restaurants"])


@router.get("")
def list_restaurants(
    city: str | None = Query(default=None),
    cuisine: str | None = Query(default=None),
    q: str | None = Query(default=None),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    max_price: int | None = Query(default=None, ge=1),
    max_eta_minutes: int | None = Query(default=None, ge=1),
    diet: str | None = Query(default=None),
    spice_level_min: int | None = Query(default=None, ge=1, le=5),
    spice_level_max: int | None = Query(default=None, ge=1, le=5),
    include_closed: bool = Query(default=False),
    limit: int = Query(default=20, ge=1, le=120),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return search_restaurants(
        db=db,
        user=user,
        city=city,
        cuisine=cuisine,
        query=q,
        min_rating=min_rating,
        max_price=max_price,
        max_eta_minutes=max_eta_minutes,
        diet=diet,
        spice_level_min=spice_level_min,
        spice_level_max=spice_level_max,
        include_closed=include_closed,
        limit=limit,
    )


@router.get("/{restaurant_id}")
def get_restaurant(
    restaurant_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_restaurant_by_id(db=db, restaurant_id=restaurant_id, user=user)


@router.get("/{restaurant_id}/menu")
def get_menu(
    restaurant_id: str,
    filter_for_user: bool = Query(default=True),
    max_price: int | None = Query(default=None, ge=1),
    spice_level_min: int | None = Query(default=None, ge=1, le=5),
    spice_level_max: int | None = Query(default=None, ge=1, le=5),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_restaurant_menu(
        db=db,
        restaurant_id=restaurant_id,
        user=user,
        filter_for_user=filter_for_user,
        max_price=max_price,
        spice_level_min=spice_level_min,
        spice_level_max=spice_level_max,
    )
