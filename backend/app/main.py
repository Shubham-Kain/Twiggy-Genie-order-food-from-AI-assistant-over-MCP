from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import auth, cart, chat, eval as eval_api, group_orders, orders, restaurants, suggestions, tts
from app.core.config import get_settings
from app.core.exceptions import TwiggyError
from app.database.connection import Base, engine
from app.mcp.server import create_mcp_asgi_app, mcp


def create_app(init_db: bool = True) -> FastAPI:
    settings = get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if init_db and settings.APP_ENV != "test":
            Base.metadata.create_all(bind=engine)
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        title="Twiggy Genie API",
        version="1.0.0",
        description="Twiggy Commerce API, Remote MCP Server (/mcp), and Genie AI Agent",
        lifespan=lifespan,
    )

    allowed_origins = [settings.FRONTEND_URL.rstrip("/")]
    if settings.APP_ENV == "development":
        allowed_origins.extend(
            [
                "http://localhost:3000",
                "http://127.0.0.1:3000",
                "http://localhost:6274",
                "http://127.0.0.1:6274",
                "http://localhost:5173",
                "http://127.0.0.1:5173",
            ]
        )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(dict.fromkeys(allowed_origins)),
        allow_origin_regex=r"https://.*\.vercel\.app",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["mcp-session-id", "Mcp-Session-Id"],
    )

    @app.middleware("http")
    async def normalize_mcp_trailing_slash(request: Request, call_next):
        # Avoid Starlette's 307 redirect on POST /mcp -> /mcp/
        if request.scope.get("path") == "/mcp":
            request.scope["path"] = "/mcp/"
        return await call_next(request)

    @app.exception_handler(TwiggyError)
    async def twiggy_error_handler(request: Request, exc: TwiggyError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"error": exc.code, "detail": exc.message},
        )

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "twiggy-genie"}

    app.include_router(auth.router)
    app.include_router(eval_api.router)
    app.include_router(restaurants.router)
    app.include_router(cart.router)
    app.include_router(orders.router)
    app.include_router(chat.router)
    app.include_router(group_orders.router)
    app.include_router(suggestions.router)
    app.include_router(tts.router)

    # Mount authenticated Streamable HTTP MCP Server at /mcp
    mcp_asgi = create_mcp_asgi_app()
    app.mount("/mcp", mcp_asgi)

    return app


app = create_app()
