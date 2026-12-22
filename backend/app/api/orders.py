import asyncio
import json
from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import decode_access_token
from app.database.models import User
from app.database.session import SessionLocal, get_db
from app.schemas.order import (
    ApproveHighValueResponse,
    OrderOut,
    PlaceOrderRequest,
    PreviewOrderRequest,
    PreviewOrderResponse,
)
from app.services.order_service import (
    approve_high_value_cart,
    cancel_user_order,
    delete_user_order,
    get_order_by_id,
    get_user_order_preferences,
    list_user_orders,
    place_order,
    preview_order,
)

router = APIRouter(prefix="/api/orders", tags=["orders"])


@router.get("/usual")
def get_usual_preferences(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_user_order_preferences(db, user)


@router.post("/approve-high-value", response_model=ApproveHighValueResponse)
def approve_high_value(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return approve_high_value_cart(db, user)


@router.post("/preview", response_model=PreviewOrderResponse)
def preview(
    req: PreviewOrderRequest = PreviewOrderRequest(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return preview_order(db, user, high_value_approval_id=req.high_value_approval_id)


@router.post("", response_model=OrderOut, status_code=status.HTTP_201_CREATED)
def create_order(
    req: PlaceOrderRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return place_order(db, user, req.confirmation_id)


@router.get("", response_model=list[OrderOut])
def list_orders(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return list_user_orders(db, user)


@router.get("/{order_id}", response_model=OrderOut)
def get_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return get_order_by_id(db, user, order_id)


@router.post("/{order_id}/cancel", response_model=OrderOut)
def cancel_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cancel_user_order(db, user, order_id)


@router.delete("/{order_id}")
def delete_order(
    order_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return delete_user_order(db, user, order_id)


@router.get("/{order_id}/stream")
async def stream_order_status(
    order_id: str,
    token: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Stream live order status updates into chat via SSE."""
    if not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Missing token query param")
    payload = decode_access_token(token)
    user = db.get(User, payload.get("sub"))
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")

    initial = get_order_by_id(db, user, order_id)

    async def event_gen():
        last_status = None
        while True:
            with SessionLocal() as session:
                u = session.get(User, user.id)
                current = get_order_by_id(session, u, order_id)
            if current["status"] != last_status:
                last_status = current["status"]
                yield f"data: {json.dumps(current, default=str)}\n\n"
            if current["status"] in {"DELIVERED", "CANCELLED"}:
                break
            await asyncio.sleep(3)

    # Emit initial snapshot immediately
    _ = initial
    return StreamingResponse(event_gen(), media_type="text/event-stream")
