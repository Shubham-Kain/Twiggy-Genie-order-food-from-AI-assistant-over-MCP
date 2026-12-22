import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.database.models import Dish, GroupOrder, GroupOrderItem, Restaurant, User
from app.database.session import get_db
from app.services.cart_service import add_item_to_cart, clear_cart, get_or_create_active_cart, serialize_cart
from app.services.safety_service import validate_restaurant_open

router = APIRouter(prefix="/api/group-orders", tags=["group-orders"])


class CreateGroupOrderRequest(BaseModel):
    restaurant_id: str | None = None
    title: str = Field(default="Group Feast", min_length=1, max_length=160)


class AddGroupItemRequest(BaseModel):
    participant_name: str = Field(..., min_length=1, max_length=80)
    dish_id: str = Field(..., min_length=1, max_length=16)
    quantity: int = Field(default=1, ge=1, le=20)


def _serialize_group_order(go: GroupOrder) -> dict:
    total = 0
    items_out = []
    for it in sorted(go.items, key=lambda x: x.created_at.isoformat() if x.created_at else ""):
        sub = it.dish.price * it.quantity
        total += sub
        items_out.append(
            {
                "id": it.id,
                "participant_name": it.participant_name,
                "dish_id": it.dish_id,
                "dish_name": it.dish.name,
                "veg_type": it.dish.veg_type,
                "unit_price": it.dish.price,
                "quantity": it.quantity,
                "subtotal": sub,
            }
        )
    return {
        "id": go.id,
        "share_code": go.share_code,
        "host_user_id": go.host_user_id,
        "restaurant_id": go.restaurant_id,
        "restaurant_name": go.restaurant.name if go.restaurant else None,
        "title": go.title,
        "status": go.status,
        "items": items_out,
        "total": total,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
def create_group_order(
    req: CreateGroupOrderRequest = CreateGroupOrderRequest(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rest_id = req.restaurant_id
    if not rest_id:
        cart = get_or_create_active_cart(db, user)
        if cart.restaurant_id:
            rest_id = cart.restaurant_id
        else:
            first_open = db.scalar(
                select(Restaurant)
                .where(Restaurant.city.ilike(user.city), Restaurant.is_open.is_(True))
                .order_by(Restaurant.rating.desc())
            )
            if first_open is None:
                raise HTTPException(status_code=404, detail="No open restaurant found in your city.")
            rest_id = first_open.id

    restaurant = db.get(Restaurant, rest_id)
    if restaurant is None:
        raise HTTPException(status_code=404, detail=f"Restaurant '{rest_id}' not found.")
    validate_restaurant_open(restaurant)

    code = f"GRP-{secrets.token_hex(3).upper()}"
    go = GroupOrder(
        share_code=code,
        host_user_id=user.id,
        restaurant_id=restaurant.id,
        title=req.title,
        status="OPEN",
    )
    db.add(go)
    db.commit()
    db.refresh(go)

    loaded = db.scalar(
        select(GroupOrder)
        .options(selectinload(GroupOrder.items).selectinload(GroupOrderItem.dish), selectinload(GroupOrder.restaurant))
        .where(GroupOrder.id == go.id)
    )
    return _serialize_group_order(loaded)


@router.get("/{share_code}")
def get_group_order(share_code: str, db: Session = Depends(get_db)):
    go = db.scalar(
        select(GroupOrder)
        .options(selectinload(GroupOrder.items).selectinload(GroupOrderItem.dish), selectinload(GroupOrder.restaurant))
        .where(GroupOrder.share_code == share_code)
    )
    if go is None:
        raise HTTPException(status_code=404, detail="Group order not found.")
    return _serialize_group_order(go)


@router.get("/{share_code}/menu")
def get_group_order_menu(share_code: str, db: Session = Depends(get_db)):
    go = db.scalar(
        select(GroupOrder).options(selectinload(GroupOrder.restaurant)).where(GroupOrder.share_code == share_code)
    )
    if go is None:
        raise HTTPException(status_code=404, detail="Group order not found.")
    dishes = db.scalars(select(Dish).where(Dish.restaurant_id == go.restaurant_id).order_by(Dish.id)).all()
    return {
        "restaurant_id": go.restaurant_id,
        "restaurant_name": go.restaurant.name,
        "dishes": [
            {
                "id": d.id,
                "name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": list(d.allergens or []),
                "price": d.price,
                "rating": d.rating,
            }
            for d in dishes
        ],
    }


@router.post("/{share_code}/items")
def add_group_order_item(share_code: str, req: AddGroupItemRequest, db: Session = Depends(get_db)):
    go = db.scalar(select(GroupOrder).where(GroupOrder.share_code == share_code))
    if go is None:
        raise HTTPException(status_code=404, detail="Group order not found.")
    if go.status != "OPEN":
        raise HTTPException(status_code=400, detail="Group order is closed.")

    dish = db.get(Dish, req.dish_id)
    if dish is None or dish.restaurant_id != go.restaurant_id:
        raise HTTPException(status_code=400, detail="Dish does not belong to this group order's restaurant.")

    item = GroupOrderItem(
        group_order_id=go.id,
        participant_name=req.participant_name.strip(),
        dish_id=dish.id,
        quantity=req.quantity,
    )
    db.add(item)
    db.commit()

    loaded = db.scalar(
        select(GroupOrder)
        .options(selectinload(GroupOrder.items).selectinload(GroupOrderItem.dish), selectinload(GroupOrder.restaurant))
        .where(GroupOrder.id == go.id)
    )
    return _serialize_group_order(loaded)


@router.post("/{share_code}/sync-to-cart")
def sync_group_order_to_host_cart(
    share_code: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    go = db.scalar(
        select(GroupOrder)
        .options(selectinload(GroupOrder.items).selectinload(GroupOrderItem.dish))
        .where(GroupOrder.share_code == share_code)
    )
    if go is None:
        raise HTTPException(status_code=404, detail="Group order not found.")
    if go.host_user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the group order host can load items into their cart.")
    if not go.items:
        raise HTTPException(status_code=400, detail="Group order has no items yet.")

    clear_cart(db, user)
    skipped: list[str] = []
    for it in go.items:
        try:
            add_item_to_cart(db, user, it.dish_id, it.quantity)
        except Exception as exc:
            skipped.append(f"{it.dish.name} ({it.participant_name}): {getattr(exc, 'message', str(exc))}")

    cart = get_or_create_active_cart(db, user)
    return {
        "cart": serialize_cart(cart, user),
        "skipped_unsafe_items": skipped,
    }
