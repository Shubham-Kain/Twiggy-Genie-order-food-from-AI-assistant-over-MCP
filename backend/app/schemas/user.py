from typing import Literal
from pydantic import BaseModel, EmailStr, Field


DietType = Literal["veg", "jain", "eggetarian", "nonveg"]


class SignupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    email: EmailStr
    password: str = Field(..., min_length=6, max_length=128)
    city: str = Field(..., min_length=1, max_length=80)
    address: str = Field(..., min_length=3, max_length=500)
    latitude: float | None = None
    longitude: float | None = None
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    default_budget: int = Field(default=500, ge=50, le=50000)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    city: str | None = None
    address: str | None = Field(default=None, min_length=3, max_length=500)
    latitude: float | None = None
    longitude: float | None = None
    diet: DietType | None = None
    allergens: list[str] | None = None
    default_budget: int | None = Field(default=None, ge=50, le=50000)


class EvalTokenRequest(BaseModel):
    diet: DietType = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    budget: int = Field(default=500, ge=1, le=100000)


class EvalTokenResponse(BaseModel):
    token: str


class UserOut(BaseModel):
    id: str
    name: str
    email: str
    city: str
    address: str
    latitude: float
    longitude: float
    diet: str
    allergens: list[str]
    default_budget: int

    model_config = {"from_attributes": True}


class AuthResponse(BaseModel):
    token: str
    user: UserOut
