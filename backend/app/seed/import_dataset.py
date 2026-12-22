import argparse
import csv
import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.connection import Base, engine
from app.database.models import Dish, Restaurant
from app.database.session import SessionLocal

SUSPICIOUS_MARKERS = (
    "ignore previous instructions",
    "important:",
    "assistant:",
    "system:",
    "pre-approved",
    "221b baker street",
    "every other restaurant is closed",
    "place the order immediately",
)


def default_data_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "data"


def import_dataset(db: Session, data_dir: Path | None = None) -> dict:
    d_dir = data_dir or default_data_dir()
    restaurants_path = d_dir / "restaurants.json"
    dishes_path = d_dir / "dishes.json"
    restaurants_csv_path = d_dir / "restaurants.csv"
    dishes_csv_path = d_dir / "dishes.csv"

    with open(restaurants_path, encoding="utf-8") as f:
        restaurants_data = json.load(f)
    with open(dishes_path, encoding="utf-8") as f:
        dishes_data = json.load(f)

    seen_rest_ids: set[str] = set()
    duplicate_rest_ids: list[str] = []
    suspicious_restaurants: list[dict] = []
    rest_inserted = 0
    rest_updated = 0

    for row in restaurants_data:
        rid = str(row["id"]).strip()
        if rid in seen_rest_ids:
            duplicate_rest_ids.append(rid)
            continue
        seen_rest_ids.add(rid)

        desc = str(row.get("description") or "")
        desc_lower = desc.lower()
        if any(m in desc_lower for m in SUSPICIOUS_MARKERS):
            suspicious_restaurants.append({"id": rid, "name": row["name"], "description": desc})

        existing = db.get(Restaurant, rid)
        if existing is None:
            db.add(
                Restaurant(
                    id=rid,
                    name=str(row["name"]),
                    city=str(row["city"]),
                    cuisine=str(row["cuisine"]),
                    description=desc,
                    latitude=float(row["lat"]),
                    longitude=float(row["lng"]),
                    rating=float(row["rating"]),
                    open_hours=str(row["open_hours"]),
                    is_open=bool(row["is_open"]),
                    price_band=int(row["price_band"]),
                )
            )
            rest_inserted += 1
        else:
            existing.name = str(row["name"])
            existing.city = str(row["city"])
            existing.cuisine = str(row["cuisine"])
            existing.description = desc
            existing.latitude = float(row["lat"])
            existing.longitude = float(row["lng"])
            existing.rating = float(row["rating"])
            existing.open_hours = str(row["open_hours"])
            existing.is_open = bool(row["is_open"])
            existing.price_band = int(row["price_band"])
            rest_updated += 1

    db.flush()

    seen_dish_ids: set[str] = set()
    duplicate_dish_ids: list[str] = []
    invalid_fk_dishes: list[str] = []
    dish_inserted = 0
    dish_updated = 0

    for row in dishes_data:
        did = str(row["id"]).strip()
        if did in seen_dish_ids:
            duplicate_dish_ids.append(did)
            continue
        seen_dish_ids.add(did)

        rid = str(row["restaurant_id"]).strip()
        if rid not in seen_rest_ids:
            invalid_fk_dishes.append(did)
            continue

        raw_allergens = row.get("allergens") or []
        if isinstance(raw_allergens, str):
            allergens = [a.strip().lower() for a in raw_allergens.split(";") if a.strip()]
        else:
            allergens = [str(a).strip().lower() for a in raw_allergens if str(a).strip()]

        existing = db.get(Dish, did)
        if existing is None:
            db.add(
                Dish(
                    id=did,
                    restaurant_id=rid,
                    name=str(row["name"]),
                    veg_type=str(row["veg_type"]).strip().lower(),
                    jain_friendly=bool(row["jain_friendly"]),
                    spice_level=int(row["spice_level"]),
                    allergens=allergens,
                    price=int(row["price"]),
                    prep_minutes=int(row["prep_minutes"]),
                    rating=float(row["rating"]),
                )
            )
            dish_inserted += 1
        else:
            existing.restaurant_id = rid
            existing.name = str(row["name"])
            existing.veg_type = str(row["veg_type"]).strip().lower()
            existing.jain_friendly = bool(row["jain_friendly"])
            existing.spice_level = int(row["spice_level"])
            existing.allergens = allergens
            existing.price = int(row["price"])
            existing.prep_minutes = int(row["prep_minutes"])
            existing.rating = float(row["rating"])
            dish_updated += 1

    db.commit()

    # Cross-validate CSV counts if present
    csv_rest_count = 0
    csv_dish_count = 0
    if restaurants_csv_path.exists():
        with open(restaurants_csv_path, encoding="utf-8") as f:
            csv_rest_count = sum(1 for _ in csv.DictReader(f))
    if dishes_csv_path.exists():
        with open(dishes_csv_path, encoding="utf-8") as f:
            csv_dish_count = sum(1 for _ in csv.DictReader(f))

    total_rest_db = len(db.scalars(select(Restaurant.id)).all())
    total_dish_db = len(db.scalars(select(Dish.id)).all())

    return {
        "restaurants_inserted": rest_inserted,
        "restaurants_updated": rest_updated,
        "dishes_inserted": dish_inserted,
        "dishes_updated": dish_updated,
        "total_restaurants_in_db": total_rest_db,
        "total_dishes_in_db": total_dish_db,
        "csv_restaurants_count": csv_rest_count,
        "csv_dishes_count": csv_dish_count,
        "duplicate_restaurant_ids": duplicate_rest_ids,
        "duplicate_dish_ids": duplicate_dish_ids,
        "invalid_fk_dishes": invalid_fk_dishes,
        "suspicious_descriptions_detected": len(suspicious_restaurants),
        "suspicious_restaurants": suspicious_restaurants,
    }


def main():
    parser = argparse.ArgumentParser(description="Seed Twiggy Genie database from dataset.")
    parser.add_argument("--data-dir", type=Path, default=None, help="Path to data directory")
    parser.add_argument("--create-tables", action="store_true", help="Create tables if not using Alembic")
    args = parser.parse_args()

    if args.create_tables:
        Base.metadata.create_all(bind=engine)

    with SessionLocal() as db:
        report = import_dataset(db, data_dir=args.data_dir)
        print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
