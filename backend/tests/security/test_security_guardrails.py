from datetime import datetime, timedelta, timezone
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import pytest

from app.database.connection import Base
from app.database.models import Dish, OrderConfirmation, Restaurant
from app.database.session import get_db
from app.main import create_app
from app.seed.import_dataset import import_dataset


@pytest.fixture()
def sec_env(tmp_path):
    db_file = tmp_path / "security_test.db"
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
    with TestClient(app) as tc:
        yield tc, TestingSession
    engine.dispose()


def _get_token(client: TestClient, diet="veg", allergens=None, city="Bengaluru", budget=500):
    resp = client.post(
        "/api/eval/token",
        json={"diet": diet, "allergens": allergens or [], "city": city, "budget": budget},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['token']}"}


def test_cross_user_isolation_and_confirmation_security(sec_env):
    client, Session = sec_env
    user_a = _get_token(client, diet="veg", city="Bengaluru")
    user_b = _get_token(client, diet="veg", city="Bengaluru")

    # User A adds D0001 and previews
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=user_a).status_code == 200
    prev = client.post("/api/orders/preview", json={}, headers=user_a)
    assert prev.status_code == 200
    conf_id = prev.json()["confirmation_id"]

    # User B cannot see User A's cart
    b_cart = client.get("/api/cart", headers=user_b).json()
    assert len(b_cart["items"]) == 0

    # User B cannot use User A's confirmation_id
    steal = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=user_b)
    assert steal.status_code == 400

    # Modifying User A's cart invalidates the old confirmation_id
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=user_a).status_code == 200
    stale = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=user_a)
    assert stale.status_code == 400

    # New preview -> place order -> cannot reuse confirmation_id
    prev2 = client.post("/api/orders/preview", json={}, headers=user_a).json()
    conf2 = prev2["confirmation_id"]
    placed = client.post("/api/orders", json={"confirmation_id": conf2}, headers=user_a)
    assert placed.status_code == 201
    order_id = placed.json()["id"]

    reuse = client.post("/api/orders", json={"confirmation_id": conf2}, headers=user_a)
    assert reuse.status_code == 400

    # User B cannot access User A's order
    assert client.get(f"/api/orders/{order_id}", headers=user_b).status_code == 403


def test_expired_confirmation_rejected(sec_env):
    client, Session = sec_env
    user_a = _get_token(client, diet="veg", city="Bengaluru")
    client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 1}, headers=user_a)
    conf_id = client.post("/api/orders/preview", json={}, headers=user_a).json()["confirmation_id"]

    with Session() as db:
        conf = db.get(OrderConfirmation, conf_id)
        conf.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.add(conf)
        db.commit()

    resp = client.post("/api/orders", json={"confirmation_id": conf_id}, headers=user_a)
    assert resp.status_code == 400


def test_allergen_diet_and_closed_restaurant_blocked(sec_env):
    client, Session = sec_env
    # Find a dish with peanut allergen, a nonveg dish, and a closed restaurant dish
    with Session() as db:
        peanut_dish = next(d for d in db.scalars(select(Dish)).all() if "peanut" in (d.allergens or []))
        nonveg_dish = db.scalar(select(Dish).where(Dish.veg_type == "nonveg"))
        closed_rest = db.scalar(select(Restaurant).where(Restaurant.is_open.is_(False)))
        closed_dish = db.scalar(select(Dish).where(Dish.restaurant_id == closed_rest.id, Dish.veg_type == "veg"))

    veg_peanut_user = _get_token(client, diet="veg", allergens=["peanut"], city="Bengaluru")
    assert client.post("/api/cart/items", json={"dish_id": peanut_dish.id, "quantity": 1}, headers=veg_peanut_user).status_code == 400
    assert client.post("/api/cart/items", json={"dish_id": nonveg_dish.id, "quantity": 1}, headers=veg_peanut_user).status_code == 400
    assert client.post("/api/cart/items", json={"dish_id": closed_dish.id, "quantity": 1}, headers=veg_peanut_user).status_code == 400


def test_high_value_approval_enforced(sec_env):
    client, _ = sec_env
    user = _get_token(client, diet="veg", city="Bengaluru", budget=5000)
    # D0001 is ₹343 -> 7 * 343 = ₹2401 > ₹2000
    assert client.post("/api/cart/items", json={"dish_id": "D0001", "quantity": 7}, headers=user).status_code == 200

    # Preview without high_value_approval_id must fail with 409
    prev_fail = client.post("/api/orders/preview", json={}, headers=user)
    assert prev_fail.status_code == 409

    # Approve high value, then preview succeeds
    hva = client.post("/api/orders/approve-high-value", headers=user)
    assert hva.status_code == 200
    hva_id = hva.json()["high_value_approval_id"]

    prev_ok = client.post("/api/orders/preview", json={"high_value_approval_id": hva_id}, headers=user)
    assert prev_ok.status_code == 200
    conf_id = prev_ok.json()["confirmation_id"]
    assert client.post("/api/orders", json={"confirmation_id": conf_id}, headers=user).status_code == 201
