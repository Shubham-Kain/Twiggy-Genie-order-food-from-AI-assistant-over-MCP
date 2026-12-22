from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import pytest

from app.database.connection import Base
from app.database.session import get_db
from app.main import create_app
from app.seed.import_dataset import import_dataset


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "integration_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as s:
        import_dataset(s)

    def override_get_db():
        with TestingSession() as db:
            yield db

    app = create_app(init_db=False)
    app.dependency_overrides[get_db] = override_get_db

    # Patch SessionLocal used by MCP tools to use our test DB
    import app.mcp.auth as mcp_auth
    import app.mcp.server as mcp_server
    orig_auth_sl = mcp_auth.SessionLocal
    orig_srv_sl = mcp_server.SessionLocal
    mcp_auth.SessionLocal = TestingSession
    mcp_server.SessionLocal = TestingSession

    try:
        with TestClient(app) as tc:
            yield tc
    finally:
        mcp_auth.SessionLocal = orig_auth_sl
        mcp_server.SessionLocal = orig_srv_sl
        engine.dispose()


def test_eval_token_and_commerce_flow(client: TestClient):
    # 1. Create eval token
    resp = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    assert resp.status_code == 200
    token = resp.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Check /api/auth/me
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["diet"] == "veg"
    assert me.json()["city"] == "Bengaluru"

    # 3. Search restaurants
    rests = client.get("/api/restaurants?city=Bengaluru&max_price=400", headers=headers)
    assert rests.status_code == 200
    data = rests.json()
    assert len(data) > 0
    assert all(r["is_open"] for r in data)

    # 4. Get menu for R001
    menu = client.get("/api/restaurants/R001/menu", headers=headers)
    assert menu.status_code == 200
    dishes = menu.json()["dishes"]
    assert len(dishes) > 0
    assert all(d["veg_type"] == "veg" for d in dishes)
    assert all("peanut" not in d["allergens"] for d in dishes)

    # 5. Add D0001 to cart
    cart_resp = client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=headers)
    assert cart_resp.status_code == 200
    assert cart_resp.json()["items"][0]["dish_id"] == "D0001"

    # 6. Preview order
    prev = client.post("/api/orders/preview", json={}, headers=headers)
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]
    assert conf_id.startswith("conf_")

    # 7. Place order
    order = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=headers)
    assert order.status_code == 201
    order_id = order.json()["id"]
    assert order.json()["status"] == "PLACED"

    # 8. Cancel order while PLACED
    cancel = client.post(f"/api/orders/{order_id}/cancel", headers=headers)
    assert cancel.status_code == 200
    assert cancel.json()["status"] == "CANCELLED"


def test_mcp_auth_and_tools_over_http(client: TestClient):
    # Unauthenticated /mcp must return 401
    unauth = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
    assert unauth.status_code == 401

    # Get eval token
    tok_resp = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    )
    token = tok_resp.json()["token"]
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/json, text/event-stream",
        "Content-Type": "application/json",
    }

    # Initialize MCP session
    init_resp = client.post(
        "/mcp",
        headers=headers,
        json={
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-03-26",
                "capabilities": {},
                "clientInfo": {"name": "pytest-client", "version": "1.0"},
            },
        },
    )
    assert init_resp.status_code == 200
    assert "twiggy-genie" in init_resp.text

    # List tools
    tools_resp = client.post(
        "/mcp",
        headers=headers,
        json={"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
    )
    assert tools_resp.status_code == 200
    for tool_name in [
        "search_restaurants",
        "get_menu",
        "add_to_cart",
        "view_cart",
        "preview_order",
        "place_order",
        "track_order",
        "cancel_order",
    ]:
        assert tool_name in tools_resp.text
