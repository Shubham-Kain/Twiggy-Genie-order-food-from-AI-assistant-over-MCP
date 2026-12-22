from contextvars import ContextVar
import json
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.security import decode_access_token
from app.database.models import User
from app.database.session import SessionLocal

_current_mcp_user_id: ContextVar[str | None] = ContextVar("current_mcp_user_id", default=None)


def get_current_mcp_user_id() -> str:
    uid = _current_mcp_user_id.get()
    if not uid:
        raise RuntimeError("No authenticated MCP user in request context.")
    return uid


class MCPBearerAuthMiddleware:
    """ASGI middleware enforcing per-request JWT Bearer authentication on /mcp."""

    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        # Allow CORS preflight requests through without Bearer auth
        if scope.get("method", "").upper() == "OPTIONS":
            await self.app(scope, receive, send)
            return

        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope.get("headers", [])}
        auth_header = headers.get("authorization", "")

        if not auth_header.startswith("Bearer "):
            await self._send_401(send, "Missing or invalid Authorization Bearer header")
            return

        token = auth_header[len("Bearer "):].strip()
        if not token:
            await self._send_401(send, "Empty Bearer token")
            return

        try:
            payload = decode_access_token(token)
            user_id = payload.get("sub")
            if not user_id:
                await self._send_401(send, "Invalid token subject")
                return
            with SessionLocal() as db:
                user = db.get(User, user_id)
                if user is None:
                    await self._send_401(send, "User not found for token")
                    return
        except Exception as exc:
            detail = getattr(exc, "detail", "Invalid or expired token")
            await self._send_401(send, str(detail))
            return

        ctx_token = _current_mcp_user_id.set(user_id)
        try:
            await self.app(scope, receive, send)
        finally:
            _current_mcp_user_id.reset(ctx_token)

    @staticmethod
    async def _send_401(send: Send, detail: str) -> None:
        body = json.dumps({"error": "unauthorized", "detail": detail}).encode("utf-8")
        await send(
            {
                "type": "http.response.start",
                "status": 401,
                "headers": [
                    (b"content-type", b"application/json"),
                    (b"www-authenticate", b"Bearer"),
                    (b"content-length", str(len(body)).encode("latin-1")),
                ],
            }
        )
        await send({"type": "http.response.body", "body": body})
