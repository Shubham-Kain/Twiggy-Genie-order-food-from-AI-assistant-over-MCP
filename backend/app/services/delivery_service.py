from math import atan2, ceil, cos, radians, sin, sqrt

from app.core.config import get_settings


def calculate_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometers using the Haversine formula."""
    earth_radius = 6371.0
    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)

    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(dlon / 2) ** 2
    )
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return round(earth_radius * c, 3)


def calculate_travel_minutes(
    distance_km: float,
    road_factor: float | None = None,
    average_speed_kmph: float | None = None,
) -> int:
    settings = get_settings()
    rf = road_factor if road_factor is not None else settings.ROAD_FACTOR
    speed = average_speed_kmph if average_speed_kmph is not None else settings.AVERAGE_SPEED_KMPH
    if speed <= 0:
        speed = 25.0
    minutes = ceil((distance_km * rf / speed) * 60)
    return max(1, minutes)


def calculate_eta_minutes(
    user_lat: float,
    user_lon: float,
    rest_lat: float,
    rest_lon: float,
    prep_minutes: int,
) -> tuple[float, int, int]:
    """Return (distance_km, travel_minutes, total_eta_minutes)."""
    distance_km = calculate_distance_km(user_lat, user_lon, rest_lat, rest_lon)
    travel_minutes = calculate_travel_minutes(distance_km)
    return distance_km, travel_minutes, prep_minutes + travel_minutes
