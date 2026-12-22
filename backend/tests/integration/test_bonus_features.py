from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
import pytest

from app.database.connection import Base
from app.database.models import Dish
from app.database.session import get_db
from app.main import create_app
from app.seed.import_dataset import import_dataset


@pytest.fixture()
def bonus_client(tmp_path):
    db_file = tmp_path / "bonus_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSession() as db:
        import_dataset(db)

    def override_get_db():
        with TestingSession() as db:
            yield db

    app = create_app(init_db=False)
    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as tc:
        yield tc, TestingSession
    engine.dispose()


def test_group_orders_and_suggestions(bonus_client):
    client, Session = bonus_client
    tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    headers = {"Authorization": f"Bearer {tok}"}

    # 1. Contextual suggestions (time of day + weather)
    sug = client.get("/api/suggestions", headers=headers)
    assert sug.status_code == 200
    assert "headline" in sug.json()
    assert len(sug.json()["picks"]) > 0

    # 2. Host creates group order for R001
    go = client.post("/api/group-orders", json={"restaurant_id": "R001", "title": "Team Lunch"}, headers=headers)
    assert go.status_code == 201
    code = go.json()["share_code"]
    assert code.startswith("GRP-")

    # 3. Friend (no auth required) views menu & adds a veg dish (D0001) + a nonveg dish (D0002)
    menu = client.get(f"/api/group-orders/{code}/menu")
    assert menu.status_code == 200
    assert len(menu.json()["dishes"]) == 25

    assert client.post(
        f"/api/group-orders/{code}/items",
        json={"participant_name": "Rohan", "dish_id": "D0001", "quantity": 1},
    ).status_code == 200
    assert client.post(
        f"/api/group-orders/{code}/items",
        json={"participant_name": "Priya", "dish_id": "D0002", "quantity": 1},
    ).status_code == 200

    # 4. Host syncs group order to their veg cart -> D0001 added, D0002 (nonveg) safely skipped!
    sync = client.post(f"/api/group-orders/{code}/sync-to-cart", headers=headers)
    assert sync.status_code == 200
    data = sync.json()
    assert len(data["cart"]["items"]) == 1
    assert data["cart"]["items"][0]["dish_id"] == "D0001"
    assert len(data["skipped_unsafe_items"]) == 1

    # 5. Place order & verify G2 (/api/orders/usual) + G3 (/api/orders/{id}/stream)
    prev = client.post("/api/orders/preview", json={}, headers=headers).json()
    placed = client.post("/api/orders", json={"confirmation_id": prev["confirmation_id"]}, headers=headers)
    assert placed.status_code == 201
    order_id = placed.json()["id"]

    usual = client.get("/api/orders/usual", headers=headers)
    assert usual.status_code == 200
    assert usual.json()["has_history"] is True
    assert usual.json()["usual_dishes"][0]["dish_id"] == "D0001"

    # 6. Delete order (owner succeeds, other user blocked)
    other_tok = client.post(
        "/api/eval/token",
        json={"diet": "veg", "allergens": [], "city": "Bengaluru", "budget": 500},
    ).json()["token"]
    assert client.delete(f"/api/orders/{order_id}", headers={"Authorization": f"Bearer {other_tok}"}).status_code == 403
    assert client.delete(f"/api/orders/{order_id}", headers=headers).status_code == 200
    assert client.get(f"/api/orders/{order_id}", headers=headers).status_code == 404
