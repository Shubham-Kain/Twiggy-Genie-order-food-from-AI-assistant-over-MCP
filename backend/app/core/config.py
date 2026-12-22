from functools import lru_cache
from pathlib import Path
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT_ENV = Path(__file__).resolve().parents[3] / ".env"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(_ROOT_ENV), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_ENV: str = "development"
    DATABASE_URL: str = "postgresql+psycopg://postgres:password@localhost:5432/twiggy_db"

    JWT_SECRET: str = "twiggy_dev_secret_key_change_in_production_32chars"
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = 1440

    LLM_PROVIDER: Literal["groq", "openrouter", "gemini", "openai"] = "groq"
    LLM_MODEL: str = "llama-3.3-70b-versatile"
    LLM_INPUT_COST_PER_1M: float = 0.0
    LLM_OUTPUT_COST_PER_1M: float = 0.0
    GROQ_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""

    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"
    MCP_SERVER_URL: str = "http://localhost:8000/mcp"

    ROAD_FACTOR: float = 1.3
    AVERAGE_SPEED_KMPH: float = 25.0
    CONFIRMATION_EXPIRE_MINUTES: int = 5
    HIGH_VALUE_THRESHOLD_INR: int = 2000
    ORDER_STEP_SECONDS: int = 15

    # Deterministic city center coordinates derived from the 6 supported cities
    CITY_CENTERS: dict[str, tuple[float, float]] = {
        "Bengaluru": (12.9716, 77.5946),
        "Mumbai": (19.0760, 72.8777),
        "Delhi": (28.6139, 77.2090),
        "Hyderabad": (17.3850, 78.4867),
        "Chennai": (13.0827, 80.2707),
        "Pune": (18.5204, 73.8567),
    }

    SUPPORTED_DIETS: tuple[str, ...] = ("veg", "jain", "eggetarian", "nonveg")
    SUPPORTED_ALLERGENS: tuple[str, ...] = (
        "peanut",
        "dairy",
        "gluten",
        "soy",
        "tree_nut",
        "egg",
        "shellfish",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
