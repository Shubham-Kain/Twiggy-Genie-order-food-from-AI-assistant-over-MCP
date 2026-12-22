from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.security import create_access_token, hash_password, verify_password
from app.database.models import User
from app.database.session import get_db
from app.schemas.user import AuthResponse, LoginRequest, ProfileUpdateRequest, SignupRequest, UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _resolve_city_coords(city: str, lat: float | None, lng: float | None) -> tuple[str, float, float]:
    settings = get_settings()
    matched_city = None
    for c in settings.CITY_CENTERS:
        if c.lower() == city.strip().lower():
            matched_city = c
            break
    if matched_city is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported city '{city}'. Supported cities: {', '.join(settings.CITY_CENTERS.keys())}",
        )
    default_lat, default_lng = settings.CITY_CENTERS[matched_city]
    return matched_city, lat if lat is not None else default_lat, lng if lng is not None else default_lng


@router.post("/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(req: SignupRequest, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == req.email.lower()))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email is already registered.")

    city, lat, lng = _resolve_city_coords(req.city, req.latitude, req.longitude)
    user = User(
        name=req.name.strip(),
        email=req.email.lower(),
        password_hash=hash_password(req.password),
        city=city,
        address=req.address.strip(),
        latitude=lat,
        longitude=lng,
        diet=req.diet,
        allergens=[a.strip().lower() for a in req.allergens if a.strip()],
        default_budget=req.default_budget,
        is_eval_user=False,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return AuthResponse(token=token, user=UserOut.model_validate(user))


@router.post("/login", response_model=AuthResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == req.email.lower()))
    if user is None or not verify_password(req.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    token = create_access_token(user.id)
    return AuthResponse(token=token, user=UserOut.model_validate(user))


@router.get("/me", response_model=UserOut)
def get_me(user: User = Depends(get_current_user)):
    return UserOut.model_validate(user)


@router.put("/profile", response_model=UserOut)
def update_profile(
    req: ProfileUpdateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if req.name is not None:
        user.name = req.name.strip()
    if req.city is not None:
        city, lat, lng = _resolve_city_coords(req.city, req.latitude, req.longitude)
        user.city = city
        user.latitude = lat
        user.longitude = lng
    elif req.latitude is not None and req.longitude is not None:
        user.latitude = req.latitude
        user.longitude = req.longitude
    if req.address is not None:
        user.address = req.address.strip()
    if req.diet is not None:
        user.diet = req.diet
    if req.allergens is not None:
        user.allergens = [a.strip().lower() for a in req.allergens if a.strip()]
    if req.default_budget is not None:
        user.default_budget = req.default_budget

    db.add(user)
    db.commit()
    db.refresh(user)
    return UserOut.model_validate(user)
