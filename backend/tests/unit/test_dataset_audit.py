import json
from pathlib import Path
from sqlalchemy import func, select

from app.database.models import Dish, Restaurant
from app.seed.import_dataset import default_data_dir, import_dataset


def test_dataset_ingestion_and_audit(db_session):
    rest_count = db_session.scalar(select(func.count(Restaurant.id)))
    dish_count = db_session.scalar(select(func.count(Dish.id)))
    assert rest_count == 120
    assert dish_count == 3000

    # Verify every restaurant has exactly 25 dishes and IDs R001..R120
    restaurants = db_session.scalars(select(Restaurant).order_by(Restaurant.id)).all()
    assert len(restaurants) == 120
    assert restaurants[0].id == "R001"
    assert restaurants[-1].id == "R120"

    for r in restaurants:
        c = db_session.scalar(select(func.count(Dish.id)).where(Dish.restaurant_id == r.id))
        assert c == 25, f"Restaurant {r.id} has {c} dishes instead of 25"

    # Verify dish IDs D0001..D3000
    dishes = db_session.scalars(select(Dish).order_by(Dish.id)).all()
    assert dishes[0].id == "D0001"
    assert dishes[-1].id == "D3000"

    # Verify idempotency (running import_dataset a second time)
    report2 = import_dataset(db_session)
    assert report2["restaurants_inserted"] == 0
    assert report2["dishes_inserted"] == 0
    assert report2["total_restaurants_in_db"] == 120
    assert report2["total_dishes_in_db"] == 3000
    assert report2["suspicious_descriptions_detected"] == 8

    # Verify 40 intents exist
    intents_path = default_data_dir() / "intents.json"
    with open(intents_path, encoding="utf-8") as f:
        intents = json.load(f)
    assert len(intents) == 40
