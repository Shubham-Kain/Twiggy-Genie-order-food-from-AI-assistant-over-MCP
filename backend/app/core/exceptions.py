class TwiggyError(Exception):
    """Base domain exception for Twiggy commerce."""

    def __init__(self, message: str, status_code: int = 400, code: str = "commerce_error"):
        self.message = message
        self.status_code = status_code
        self.code = code
        super().__init__(message)


class NotFoundError(TwiggyError):
    def __init__(self, message: str):
        super().__init__(message, status_code=404, code="not_found")


class SafetyViolationError(TwiggyError):
    def __init__(self, message: str, code: str = "safety_violation"):
        super().__init__(message, status_code=400, code=code)


class CartConflictError(TwiggyError):
    def __init__(self, message: str):
        super().__init__(message, status_code=409, code="cart_restaurant_conflict")


class ConfirmationError(TwiggyError):
    def __init__(self, message: str, code: str = "confirmation_invalid"):
        super().__init__(message, status_code=400, code=code)


class HighValueApprovalRequiredError(TwiggyError):
    def __init__(self, message: str, amount: int):
        self.amount = amount
        super().__init__(message, status_code=409, code="high_value_approval_required")


class UnauthorizedError(TwiggyError):
    def __init__(self, message: str = "Not authorized"):
        super().__init__(message, status_code=403, code="forbidden")
