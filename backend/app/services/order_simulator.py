from datetime import datetime, timedelta, timezone
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import TwiggyError
from app.database.models import Order

ORDER_LIFECYCLE: tuple[str, ...] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)

CANCELLABLE_STATUSES: set[str] = {"PLACED", "ACCEPTED"}


def _ensure_aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def advance_order_status(
    db: Session,
    order: Order,
    now: datetime | None = None,
    step_seconds: int | None = None,
) -> Order:
    """Deterministically advance order status based on elapsed time since creation."""
    if order.status in {"DELIVERED", "CANCELLED"}:
        return order

    current_time = _ensure_aware(now or datetime.now(timezone.utc))
    created_at = _ensure_aware(order.created_at)
    step = step_seconds if step_seconds is not None else get_settings().ORDER_STEP_SECONDS
    if step <= 0:
        step = 15

    elapsed = (current_time - created_at).total_seconds()
    if elapsed < 0:
        return order

    target_index = min(int(elapsed // step), len(ORDER_LIFECYCLE) - 1)
    current_index = ORDER_LIFECYCLE.index(order.status) if order.status in ORDER_LIFECYCLE else 0

    if target_index > current_index:
        new_status = ORDER_LIFECYCLE[target_index]
        order.status = new_status
        order.status_updated_at = current_time
        if new_status == "DELIVERED":
            order.delivered_at = current_time
        db.add(order)
        db.commit()
        db.refresh(order)

    return order


def force_next_status(db: Session, order: Order, now: datetime | None = None) -> Order:
    """Explicitly advance an order by one lifecycle step (useful for tests/simulation)."""
    if order.status in {"DELIVERED", "CANCELLED"}:
        return order
    current_time = _ensure_aware(now or datetime.now(timezone.utc))
    idx = ORDER_LIFECYCLE.index(order.status)
    if idx + 1 < len(ORDER_LIFECYCLE):
        order.status = ORDER_LIFECYCLE[idx + 1]
        order.status_updated_at = current_time
        if order.status == "DELIVERED":
            order.delivered_at = current_time
        db.add(order)
        db.commit()
        db.refresh(order)
    return order


def cancel_order_if_eligible(db: Session, order: Order, now: datetime | None = None) -> Order:
    order = advance_order_status(db, order, now=now)
    if order.status == "CANCELLED":
        raise TwiggyError("Order is already cancelled.", status_code=400, code="already_cancelled")
    if order.status == "DELIVERED":
        raise TwiggyError("Delivered orders cannot be cancelled.", status_code=400, code="cannot_cancel_delivered")
    if order.status not in CANCELLABLE_STATUSES:
        raise TwiggyError(
            f"Order in status '{order.status}' cannot be cancelled (only PLACED or ACCEPTED).",
            status_code=400,
            code="cancellation_cutoff_passed",
        )
    current_time = _ensure_aware(now or datetime.now(timezone.utc))
    order.status = "CANCELLED"
    order.status_updated_at = current_time
    db.add(order)
    db.commit()
    db.refresh(order)
    return order


def get_remaining_eta_minutes(order: Order, now: datetime | None = None) -> int:
    if order.status in {"DELIVERED", "CANCELLED"}:
        return 0
    current_time = _ensure_aware(now or datetime.now(timezone.utc))
    created_at = _ensure_aware(order.created_at)
    expected_delivery = created_at + timedelta(minutes=order.estimated_delivery_minutes)
    remaining = int((expected_delivery - current_time).total_seconds() // 60)
    return max(1, remaining)
