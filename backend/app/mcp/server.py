from typing import Any
from mcp.server.mcpserver import MCPServer
from mcp.server.transport_security import TransportSecuritySettings

from app.core.exceptions import TwiggyError
from app.database.models import User
from app.database.session import SessionLocal
from app.mcp.auth import MCPBearerAuthMiddleware, get_current_mcp_user_id
from app.services import cart_service, menu_service, order_service, restaurant_service

mcp = MCPServer(name="twiggy-genie")


def _get_user(db) -> User:
    user_id = get_current_mcp_user_id()
    user = db.get(User, user_id)
    if user is None:
        raise TwiggyError("Authenticated user not found.", status_code=401, code="user_not_found")
    return user


def _json_safe(obj: Any) -> Any:
    """Convert datetime objects to ISO strings for MCP JSON responses."""
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_safe(v) for v in obj]
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return obj


@mcp.tool()
def search_restaurants(
    city: str | None = None,
    cuisine: str | None = None,
    query: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta_minutes: int | None = None,
    diet: str | None = None,
    spice_level_min: int | None = None,
    spice_level_max: int | None = None,
    limit: int = 10,
) -> dict:
    """Search open restaurants and matching safe dishes filtered by city, cuisine, price, rating, ETA, diet, and spice level."""
    with SessionLocal() as db:
        user = _get_user(db)
        results = restaurant_service.search_restaurants(
            db=db,
            user=user,
            city=city,
            cuisine=cuisine,
            query=query,
            min_rating=min_rating,
            max_price=max_price,
            max_eta_minutes=max_eta_minutes,
            diet=diet,
            spice_level_min=spice_level_min,
            spice_level_max=spice_level_max,
            include_closed=False,
            limit=max(1, min(limit, 30)),
        )
        return _json_safe({"restaurants": results, "count": len(results)})


@mcp.tool()
def get_menu(
    restaurant_id: str,
    max_price: int | None = None,
    spice_level_min: int | None = None,
    spice_level_max: int | None = None,
) -> dict:
    """Get a restaurant's menu filtered for the authenticated user's diet and allergen restrictions."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            menu = menu_service.get_restaurant_menu(
                db=db,
                restaurant_id=restaurant_id,
                user=user,
                filter_for_user=True,
                max_price=max_price,
                spice_level_min=spice_level_min,
                spice_level_max=spice_level_max,
            )
            return _json_safe(menu)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


@mcp.tool()
def add_to_cart(dish_id: str, quantity: int = 1) -> dict:
    """Add a dish to the authenticated user's cart after enforcing diet, allergen, and open-restaurant checks."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            cart = cart_service.add_item_to_cart(db=db, user=user, dish_id=dish_id, quantity=quantity)
            return _json_safe(cart)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


@mcp.tool()
def view_cart() -> dict:
    """View the authenticated user's active cart, items, subtotal, and estimated delivery time."""
    with SessionLocal() as db:
        user = _get_user(db)
        cart = cart_service.get_or_create_active_cart(db, user)
        return _json_safe(cart_service.serialize_cart(cart, user))


@mcp.tool()
def update_cart_item(item_id: str, quantity: int) -> dict:
    """Update the quantity of an item in the user's cart (set quantity=0 to remove)."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            cart = cart_service.update_cart_item(db, user, item_id, quantity)
            return _json_safe(cart)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


@mcp.tool()
def remove_from_cart(item_id: str) -> dict:
    """Remove an item from the authenticated user's cart."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            cart = cart_service.remove_cart_item(db, user, item_id)
            return _json_safe(cart)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


@mcp.tool()
def approve_high_value_order() -> dict:
    """Record explicit server-side approval for orders exceeding ₹2,000."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            approval = order_service.approve_high_value_cart(db, user)
            return _json_safe(approval)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


@mcp.tool()
def preview_order(high_value_approval_id: str | None = None) -> dict:
    """Preview the active cart, compute final total and ETA, and generate a short-lived confirmation_id."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            preview = order_service.preview_order(
                db=db,
                user=user,
                high_value_approval_id=high_value_approval_id,
            )
            return _json_safe(preview)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


@mcp.tool()
def place_order(confirmation_id: str) -> dict:
    """Place an order using a valid, unexpired, single-use confirmation_id from preview_order."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            order = order_service.place_order(db=db, user=user, confirmation_id=confirmation_id)
            return _json_safe(order)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


@mcp.tool()
def track_order(order_id: str) -> dict:
    """Track the current status and ETA of an order belonging to the authenticated user."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            order = order_service.get_order_by_id(db=db, user=user, order_id=order_id)
            return _json_safe(order)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


@mcp.tool()
def cancel_order(order_id: str) -> dict:
    """Cancel an eligible order (PLACED or ACCEPTED) belonging to the authenticated user."""
    with SessionLocal() as db:
        user = _get_user(db)
        try:
            order = order_service.cancel_user_order(db=db, user=user, order_id=order_id)
            return _json_safe(order)
        except TwiggyError as exc:
            return {"error": exc.code, "message": exc.message}


def create_mcp_asgi_app():
    starlette_app = mcp.streamable_http_app(
        streamable_http_path="/",
        stateless_http=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )
    return MCPBearerAuthMiddleware(starlette_app)
