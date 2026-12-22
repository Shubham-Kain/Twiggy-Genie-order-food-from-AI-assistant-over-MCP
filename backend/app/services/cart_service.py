from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import CartConflictError, NotFoundError, TwiggyError
from app.database.models import Cart, CartItem, Dish, Restaurant, User
from app.services.delivery_service import calculate_eta_minutes
from app.services.safety_service import requires_high_value_approval, validate_dish_for_user


def get_or_create_active_cart(db: Session, user: User) -> Cart:
    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.user_id == user.id, Cart.status == "ACTIVE")
        .order_by(Cart.created_at.desc())
    )
    if cart is None:
        cart = Cart(user_id=user.id, status="ACTIVE", version=1)
        db.add(cart)
        db.commit()
        db.refresh(cart)
    return cart


def serialize_cart(cart: Cart, user: User) -> dict:
    items_out: list[dict] = []
    subtotal = 0
    max_prep = 0
    for item in sorted(cart.items, key=lambda x: x.created_at):
        d = item.dish
        line_total = d.price * item.quantity
        subtotal += line_total
        if d.prep_minutes > max_prep:
            max_prep = d.prep_minutes
        items_out.append(
            {
                "id": item.id,
                "dish_id": d.id,
                "dish_name": d.name,
                "veg_type": d.veg_type,
                "jain_friendly": d.jain_friendly,
                "spice_level": d.spice_level,
                "allergens": list(d.allergens or []),
                "unit_price": d.price,
                "quantity": item.quantity,
                "subtotal": line_total,
                "prep_minutes": d.prep_minutes,
            }
        )

    eta_minutes = None
    if cart.restaurant is not None and items_out:
        _, _, eta_minutes = calculate_eta_minutes(
            user.latitude,
            user.longitude,
            cart.restaurant.latitude,
            cart.restaurant.longitude,
            max_prep,
        )

    return {
        "id": cart.id,
        "user_id": cart.user_id,
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": cart.restaurant.name if cart.restaurant else None,
        "restaurant_is_open": cart.restaurant.is_open if cart.restaurant else None,
        "version": cart.version,
        "items": items_out,
        "subtotal": subtotal,
        "total": subtotal,
        "estimated_delivery_minutes": eta_minutes,
        "requires_high_value_approval": requires_high_value_approval(subtotal),
    }


def add_item_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1) -> dict:
    if quantity < 1 or quantity > 50:
        raise TwiggyError("Quantity must be between 1 and 50.", status_code=400, code="invalid_quantity")

    dish = db.get(Dish, dish_id)
    if dish is None:
        raise NotFoundError(f"Dish '{dish_id}' not found.")

    restaurant = db.get(Restaurant, dish.restaurant_id)
    if restaurant is None:
        raise NotFoundError(f"Restaurant '{dish.restaurant_id}' not found.")

    # Enforce safety rules in code before touching cart
    validate_dish_for_user(user, restaurant, dish)

    cart = get_or_create_active_cart(db, user)

    if cart.restaurant_id is not None and cart.restaurant_id != restaurant.id and len(cart.items) > 0:
        raise CartConflictError(
            f"Your active cart contains items from '{cart.restaurant.name}' ({cart.restaurant_id}). "
            f"Clear your cart before adding dishes from '{restaurant.name}' ({restaurant.id})."
        )

    cart.restaurant_id = restaurant.id
    existing_item = next((i for i in cart.items if i.dish_id == dish.id), None)
    if existing_item is not None:
        existing_item.quantity += quantity
    else:
        existing_item = CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity)
        db.add(existing_item)

    cart.version += 1
    db.add(cart)
    db.commit()

    # Reload with relationships
    db.expire_all()
    refreshed = get_or_create_active_cart(db, user)
    return serialize_cart(refreshed, user)


def update_cart_item(db: Session, user: User, item_id: str, quantity: int) -> dict:
    cart = get_or_create_active_cart(db, user)
    target = next((i for i in cart.items if i.id == item_id or i.dish_id == item_id), None)
    if target is None:
        raise NotFoundError(f"Cart item '{item_id}' not found in your cart.")

    if quantity <= 0:
        db.delete(target)
    else:
        if quantity > 50:
            raise TwiggyError("Quantity cannot exceed 50.", status_code=400, code="invalid_quantity")
        target.quantity = quantity
        db.add(target)

    cart.version += 1
    db.flush()

    remaining = db.scalars(select(CartItem).where(CartItem.cart_id == cart.id)).all()
    if not remaining:
        cart.restaurant_id = None
    db.add(cart)
    db.commit()

    db.expire_all()
    refreshed = get_or_create_active_cart(db, user)
    return serialize_cart(refreshed, user)


def remove_cart_item(db: Session, user: User, item_id: str) -> dict:
    return update_cart_item(db, user, item_id, 0)


def clear_cart(db: Session, user: User) -> dict:
    cart = get_or_create_active_cart(db, user)
    for item in list(cart.items):
        db.delete(item)
    cart.restaurant_id = None
    cart.version += 1
    db.add(cart)
    db.commit()
    db.expire_all()
    refreshed = get_or_create_active_cart(db, user)
    return serialize_cart(refreshed, user)
