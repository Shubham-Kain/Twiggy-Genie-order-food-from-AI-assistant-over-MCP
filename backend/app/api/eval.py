import secrets
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import create_access_token, hash_password
from app.database.models import User
from app.database.session import get_db
from app.schemas.user import EvalTokenRequest, EvalTokenResponse

router = APIRouter(prefix="/api/eval", tags=["eval"])


@router.post("/token", response_model=EvalTokenResponse)
def create_eval_token(req: EvalTokenRequest, db: Session = Depends(get_db)):
    settings = get_settings()
    matched_city = None
    for c in settings.CITY_CENTERS:
        if c.lower() == req.city.strip().lower():
            matched_city = c
            break
    if matched_city is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported city '{req.city}'. Supported cities: {', '.join(settings.CITY_CENTERS.keys())}",
        )

    lat, lng = settings.CITY_CENTERS[matched_city]
    rand_tag = secrets.token_hex(6)
    user = User(
        name=f"Eval User {rand_tag}",
        email=f"eval_{rand_tag}@twiggy.local",
        password_hash=hash_password(secrets.token_urlsafe(16)),
        city=matched_city,
        address=f"MG Road, Central {matched_city}",
        latitude=lat,
        longitude=lng,
        diet=req.diet,
        allergens=[a.strip().lower() for a in req.allergens if a.strip()],
        default_budget=req.budget,
        is_eval_user=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id, extra_claims={"eval": True})
    return EvalTokenResponse(token=token)
