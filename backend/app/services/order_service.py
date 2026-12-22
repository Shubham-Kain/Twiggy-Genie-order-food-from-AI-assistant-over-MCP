from datetime import datetime, timedelta, timezone
import hashlib
import json
import secrets
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import (
    ConfirmationError,
    HighValueApprovalRequiredError,
    NotFoundError,
    UnauthorizedError,
)
from app.database.models import (
    Cart,
    CartItem,
    HighValueApproval,
    Order,
    OrderConfirmation,
    OrderItem,
    User,
)
from app.services.cart_service import get_or_create_active_cart, serialize_cart
from app.services.delivery_service import calculate_eta_minutes
from app.services.order_simulator import advance_order_status, cancel_order_if_eligible
from app.services.safety_service import requires_high_value_approval, validate_order


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _compute_cart_snapshot_hash(cart: Cart) -> str:
    payload = {
        "cart_id": cart.id,
        "restaurant_id": cart.restaurant_id,
        "version": cart.version,
        "items": sorted(
            [
                {"dish_id": i.dish_id, "quantity": i.quantity, "price": i.dish.price}
                for i in cart.items
            ],
            key=lambda x: x["dish_id"],
        ),
    }
    raw = json.dumps(payload, sort_keys=True)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def approve_high_value_cart(db: Session, user: User) -> dict:
    cart = get_or_create_active_cart(db, user)
    total = validate_order(user, cart)
    settings = get_settings()
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=settings.CONFIRMATION_EXPIRE_MINUTES)
    approval = HighValueApproval(
        id=f"hva_{secrets.token_urlsafe(18)}",
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        amount=total,
        expires_at=expires_at,
    )
    db.add(approval)
    db.commit()
    db.refresh(approval)
    return {
        "high_value_approval_id": approval.id,
        "cart_id": cart.id,
        "cart_version": cart.version,
        "amount": total,
        "expires_at": approval.expires_at,
    }


def preview_order(
    db: Session,
    user: User,
    high_value_approval_id: str | None = None,
) -> dict:
    cart = get_or_create_active_cart(db, user)
    total = validate_order(user, cart)
    settings = get_settings()
    now = datetime.now(timezone.utc)

    needs_hva = requires_high_value_approval(total)
    if needs_hva:
        if not high_value_approval_id:
            raise HighValueApprovalRequiredError(
                f"Order total ₹{total} exceeds ₹{settings.HIGH_VALUE_THRESHOLD_INR}. "
                "Explicit high-value approval is required before generating an order confirmation.",
                amount=total,
            )
        hva = db.get(HighValueApproval, high_value_approval_id)
        if hva is None or hva.user_id != user.id:
            raise ConfirmationError("Invalid high-value approval ID.", code="invalid_high_value_approval")
        if hva.used_at is not None:
            raise ConfirmationError("High-value approval ID has already been used.", code="used_high_value_approval")
        if _ensure_aware(hva.expires_at) < now:
            raise ConfirmationError("High-value approval ID has expired.", code="expired_high_value_approval")
        if hva.cart_id != cart.id or hva.cart_version != cart.version or hva.amount != total:
            raise ConfirmationError(
                "Cart has changed since high-value approval was granted. Please re-approve.",
                code="stale_high_value_approval",
            )

    cart_data = serialize_cart(cart, user)
    snapshot_hash = _compute_cart_snapshot_hash(cart)
    expires_at = now + timedelta(minutes=settings.CONFIRMATION_EXPIRE_MINUTES)

    confirmation = OrderConfirmation(
        id=f"conf_{secrets.token_urlsafe(20)}",
        user_id=user.id,
        cart_id=cart.id,
        cart_version=cart.version,
        cart_snapshot_hash=snapshot_hash,
        amount=total,
        expires_at=expires_at,
    )
    db.add(confirmation)
    db.commit()
    db.refresh(confirmation)

    return {
        "confirmation_id": confirmation.id,
        "cart_id": cart.id,
        "cart_version": cart.version,
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": cart.restaurant.name,
        "items": cart_data["items"],
        "subtotal": total,
        "total": total,
        "estimated_delivery_minutes": cart_data["estimated_delivery_minutes"],
        "delivery_address": user.address,
        "expires_at": confirmation.expires_at,
        "requires_high_value_approval": needs_hva,
        "high_value_approved": True,
    }


def place_order(db: Session, user: User, confirmation_id: str) -> dict:
    if not confirmation_id:
        raise ConfirmationError("confirmation_id is required.", code="missing_confirmation")

    now = datetime.now(timezone.utc)

    # Atomic check & consume inside transaction
    conf = db.scalar(
        select(OrderConfirmation)
        .where(OrderConfirmation.id == confirmation_id)
        .with_for_update()
    )
    if conf is None:
        raise ConfirmationError("Invalid confirmation ID.", code="invalid_confirmation")
    if conf.user_id != user.id:
        raise ConfirmationError("Confirmation ID does not belong to you.", code="confirmation_ownership_mismatch")
    if conf.used_at is not None:
        raise ConfirmationError("Confirmation ID has already been used.", code="confirmation_already_used")
    if _ensure_aware(conf.expires_at) < now:
        raise ConfirmationError("Confirmation ID has expired. Please preview the order again.", code="confirmation_expired")

    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.id == conf.cart_id, Cart.user_id == user.id)
        .with_for_update()
    )
    if cart is None or cart.status != "ACTIVE":
        raise ConfirmationError("Associated cart is no longer active.", code="cart_inactive")

    total = validate_order(user, cart)
    snapshot_hash = _compute_cart_snapshot_hash(cart)
    if (
        cart.version != conf.cart_version
        or snapshot_hash != conf.cart_snapshot_hash
        or total != conf.amount
    ):
        raise ConfirmationError(
            "Cart was modified after preview. Please run preview_order again.",
            code="cart_modified_after_preview",
        )

    max_prep = max(i.dish.prep_minutes for i in cart.items)
    _, _, eta_minutes = calculate_eta_minutes(
        user.latitude,
        user.longitude,
        cart.restaurant.latitude,
        cart.restaurant.longitude,
        max_prep,
    )

    order_id = f"ORD-{secrets.token_hex(5).upper()}"
    order = Order(
        id=order_id,
        user_id=user.id,
        restaurant_id=cart.restaurant_id,
        cart_id=cart.id,
        status="PLACED",
        subtotal=total,
        total=total,
        estimated_delivery_minutes=eta_minutes,
        delivery_address=user.address,
        status_updated_at=now,
    )
    db.add(order)

    for ci in cart.items:
        oi = OrderItem(
            order_id=order_id,
            dish_id=ci.dish_id,
            dish_name_snapshot=ci.dish.name,
            unit_price_snapshot=ci.dish.price,
            quantity=ci.quantity,
            subtotal=ci.dish.price * ci.quantity,
        )
        db.add(oi)

    # Mark confirmation used & mark cart checked out
    conf.used_at = now
    cart.status = "CHECKED_OUT"
    db.add(conf)
    db.add(cart)
    db.commit()

    db.expire_all()
    created = get_order_by_id(db, user, order_id)
    return created


def serialize_order(order: Order) -> dict:
    return {
        "id": order.id,
        "user_id": order.user_id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant.name if order.restaurant else None,
        "status": order.status,
        "subtotal": order.subtotal,
        "total": order.total,
        "estimated_delivery_minutes": order.estimated_delivery_minutes,
        "delivery_address": order.delivery_address,
        "created_at": order.created_at,
        "updated_at": order.updated_at,
        "delivered_at": order.delivered_at,
        "items": [
            {
                "id": item.id,
                "dish_id": item.dish_id,
                "dish_name_snapshot": item.dish_name_snapshot,
                "unit_price_snapshot": item.unit_price_snapshot,
                "quantity": item.quantity,
                "subtotal": item.subtotal,
            }
            for item in order.items
        ],
    }


def list_user_orders(db: Session, user: User) -> list[dict]:
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .where(Order.user_id == user.id)
        .order_by(Order.created_at.desc())
    ).all()
    result = []
    for o in orders:
        o = advance_order_status(db, o)
        result.append(serialize_order(o))
    return result


def get_order_by_id(db: Session, user: User, order_id: str, now: datetime | None = None) -> dict:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .where(Order.id == order_id)
    )
    if order is None:
        raise NotFoundError(f"Order '{order_id}' not found.")
    if order.user_id != user.id:
        raise UnauthorizedError("You do not have access to this order.")
    order = advance_order_status(db, order, now=now)
    return serialize_order(order)


def cancel_user_order(db: Session, user: User, order_id: str, now: datetime | None = None) -> dict:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .where(Order.id == order_id)
    )
    if order is None:
        raise NotFoundError(f"Order '{order_id}' not found.")
    if order.user_id != user.id:
        raise UnauthorizedError("You do not have access to this order.")
    order = cancel_order_if_eligible(db, order, now=now)
    return serialize_order(order)


def delete_user_order(db: Session, user: User, order_id: str) -> dict:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items))
        .where(Order.id == order_id)
    )
    if order is None:
        raise NotFoundError(f"Order '{order_id}' not found.")
    if order.user_id != user.id:
        raise UnauthorizedError("You do not have access to delete this order.")
    db.delete(order)
    db.commit()
    return {"deleted": True, "order_id": order_id}


def get_user_order_preferences(db: Session, user: User) -> dict:
    """Summarize user's past non-cancelled orders for preference memory ('your usual')."""
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .where(Order.user_id == user.id, Order.status != "CANCELLED")
        .order_by(Order.created_at.desc())
        .limit(20)
    ).all()
    if not orders:
        return {"has_history": False, "favorite_restaurants": [], "usual_dishes": []}

    rest_counts: dict[str, dict] = {}
    dish_counts: dict[str, dict] = {}
    for o in orders:
        r_name = o.restaurant.name if o.restaurant else o.restaurant_id
        r_entry = rest_counts.setdefault(
            o.restaurant_id, {"restaurant_id": o.restaurant_id, "restaurant_name": r_name, "orders": 0}
        )
        r_entry["orders"] += 1
        for it in o.items:
            d_entry = dish_counts.setdefault(
                it.dish_id,
                {
                    "dish_id": it.dish_id,
                    "dish_name": it.dish_name_snapshot,
                    "restaurant_id": o.restaurant_id,
                    "restaurant_name": r_name,
                    "count": 0,
                },
            )
            d_entry["count"] += it.quantity

    fav_rests = sorted(rest_counts.values(), key=lambda x: -x["orders"])[:3]
    usual_dishes = sorted(dish_counts.values(), key=lambda x: -x["count"])[:5]
    return {
        "has_history": True,
        "favorite_restaurants": fav_rests,
        "usual_dishes": usual_dishes,
    }
