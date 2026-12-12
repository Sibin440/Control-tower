from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from dotenv import load_dotenv
from pydantic import BaseModel, Field

BACKEND_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BACKEND_DIR / ".env")


class Settings(BaseModel):
    """Application settings loaded from environment variables."""

    app_name: str = "ClaimGuard Control Tower"
    app_version: str = "0.1.0"
    environment: str = Field(default_factory=lambda: os.getenv("ENVIRONMENT", "development"))

    gemini_api_key: str = Field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    gemini_model: str = Field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
    )
    jwt_secret: str = Field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-jwt-secret"))
    hmac_secret: str = Field(default_factory=lambda: os.getenv("HMAC_SECRET", "dev-hmac-secret"))

    database_url: str = Field(
        default_factory=lambda: os.getenv("DATABASE_URL", "sqlite:///./claimguard.db")
    )
    checkpoint_db_path: str = Field(
        default_factory=lambda: os.getenv("CHECKPOINT_DB_PATH", "./claimguard_checkpoints.db")
    )

    frontend_origins_raw: str = Field(
        default_factory=lambda: os.getenv(
            "FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        )
    )
    backend_host: str = Field(default_factory=lambda: os.getenv("BACKEND_HOST", "0.0.0.0"))
    backend_port: int = Field(default_factory=lambda: int(os.getenv("BACKEND_PORT", "8000")))

    @property
    def frontend_origins(self) -> list[str]:
        return [origin.strip() for origin in self.frontend_origins_raw.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
