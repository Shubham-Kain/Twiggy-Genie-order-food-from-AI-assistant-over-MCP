from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.models import User
from app.database.session import get_db
from app.schemas.cart import AddCartItemRequest, CartOut, UpdateCartItemRequest
from app.services.cart_service import (
    add_item_to_cart,
    clear_cart,
    get_or_create_active_cart,
    remove_cart_item,
    serialize_cart,
    update_cart_item,
)

router = APIRouter(prefix="/api/cart", tags=["cart"])


@router.get("", response_model=CartOut)
def view_cart(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    cart = get_or_create_active_cart(db, user)
    return serialize_cart(cart, user)


@router.post("/items", response_model=CartOut)
def add_cart_item(
    req: AddCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return add_item_to_cart(db, user, req.dish_id, req.quantity)


@router.put("/items/{item_id}", response_model=CartOut)
def update_item(
    item_id: str,
    req: UpdateCartItemRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return update_cart_item(db, user, item_id, req.quantity)


@router.delete("/items/{item_id}", response_model=CartOut)
def delete_item(
    item_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return remove_cart_item(db, user, item_id)


@router.delete("", response_model=CartOut)
def empty_cart(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return clear_cart(db, user)
