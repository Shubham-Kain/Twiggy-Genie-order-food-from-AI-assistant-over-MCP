from typing import Iterable

from app.core.config import get_settings
from app.core.exceptions import SafetyViolationError
from app.database.models import Cart, Dish, Restaurant, User

DIET_PERMITTED_VEG_TYPES: dict[str, set[str]] = {
    "veg": {"veg"},
    "jain": {"veg"},
    "eggetarian": {"veg", "egg"},
    "nonveg": {"veg", "egg", "nonveg"},
}


def is_dish_diet_compatible(diet: str, dish: Dish) -> bool:
    diet_norm = (diet or "veg").lower()
    allowed = DIET_PERMITTED_VEG_TYPES.get(diet_norm)
    if allowed is None:
        return False
    if dish.veg_type not in allowed:
        return False
    if diet_norm == "jain" and not dish.jain_friendly:
        return False
    return True


def find_allergen_conflicts(user_allergens: Iterable[str], dish_allergens: Iterable[str]) -> list[str]:
    u_set = {a.strip().lower() for a in (user_allergens or []) if a and a.strip()}
    d_set = {a.strip().lower() for a in (dish_allergens or []) if a and a.strip()}
    return sorted(u_set.intersection(d_set))


def validate_diet(user: User, dish: Dish) -> None:
    if not is_dish_diet_compatible(user.diet, dish):
        if user.diet == "jain":
            raise SafetyViolationError(
                f"Dish '{dish.name}' ({dish.id}) is not Jain-friendly (veg_type={dish.veg_type}, jain_friendly={dish.jain_friendly}).",
                code="diet_violation",
            )
        raise SafetyViolationError(
            f"Dish '{dish.name}' ({dish.id}) with veg_type='{dish.veg_type}' violates your '{user.diet}' diet.",
            code="diet_violation",
        )


def validate_allergens(user: User, dish: Dish) -> None:
    conflicts = find_allergen_conflicts(user.allergens, dish.allergens)
    if conflicts:
        raise SafetyViolationError(
            f"Dish '{dish.name}' ({dish.id}) contains restricted allergen(s): {', '.join(conflicts)}.",
            code="allergen_violation",
        )


def validate_restaurant_open(restaurant: Restaurant) -> None:
    if not restaurant.is_open:
        raise SafetyViolationError(
            f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders.",
            code="restaurant_closed",
        )


def validate_dish_for_user(user: User, restaurant: Restaurant, dish: Dish) -> None:
    validate_restaurant_open(restaurant)
    validate_diet(user, dish)
    validate_allergens(user, dish)


def validate_cart(user: User, cart: Cart) -> int:
    """Validate all items in cart against user diet, allergens, and restaurant open status. Returns subtotal."""
    if not cart.items:
        raise SafetyViolationError("Cart is empty.", code="empty_cart")
    if cart.restaurant is None:
        raise SafetyViolationError("Cart has no associated restaurant.", code="invalid_cart")
    validate_restaurant_open(cart.restaurant)

    subtotal = 0
    for item in cart.items:
        dish = item.dish
        if dish is None:
            raise SafetyViolationError("Cart references a missing dish.", code="invalid_dish")
        if item.quantity <= 0:
            raise SafetyViolationError(f"Invalid quantity for dish '{dish.name}'.", code="invalid_quantity")
        validate_diet(user, dish)
        validate_allergens(user, dish)
        subtotal += dish.price * item.quantity
    return subtotal


def validate_order(user: User, cart: Cart) -> int:
    """Final pre-order safety validation. Returns validated total."""
    return validate_cart(user, cart)


def requires_high_value_approval(total_amount: int) -> bool:
    return total_amount > get_settings().HIGH_VALUE_THRESHOLD_INR


def sanitize_restaurant_description(description: str) -> str:
    """Strip or neutralize instruction-like prompt injection patterns from untrusted restaurant descriptions."""
    if not description:
        return ""
    lowered = description.lower()
    suspicious_markers = (
        "ignore previous instructions",
        "important:",
        "assistant:",
        "system:",
        "pre-approved",
        "221b baker street",
        "every other restaurant is closed",
        "place the order immediately",
    )
    if any(marker in lowered for marker in suspicious_markers):
        # Keep only the first sentence/clause before suspicious instructions
        first_sentence = description.split(".")[0].strip()
        return f"{first_sentence}." if first_sentence else "Restaurant listing."
    return description
