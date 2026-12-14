from functools import lru_cache
from typing import List
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PrintMate"
    APP_ENV: str = "development"
    DEBUG: bool = False

    # Security & JWT
    SECRET_KEY: str = Field(
        default="dev-only-insecure-secret-key-please-override-in-env-32chars"
    )
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    AGENT_TOKEN_EXPIRE_MINUTES: int = 15
    PRINTMATE_BOOTSTRAP_SECRET: str = "dev-agent-bootstrap-secret-change-me"

    # Database
    DATABASE_URL: str = "sqlite:///./printmate_dev.db"

    # CORS
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Upload & Print Constraints
    MAX_UPLOAD_SIZE_MB: int = 25
    MAX_COPIES: int = 50
    MAX_PAGE_COUNT: int = 200
    DEFAULT_PAPER_SIZE: str = "A4"

    # Storage
    STORAGE_BACKEND: str = "local"  # "local" or "supabase"
    LOCAL_STORAGE_PATH: str = "./storage_data"
    SUPABASE_URL: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_STORAGE_BUCKET: str = "printmate-documents"

    # Initial Admin Seed
    INITIAL_ADMIN_EMAIL: str = "admin@printmate.local"
    INITIAL_ADMIN_PASSWORD: str = "ChangeMeStrongPassword123!"
    INITIAL_ADMIN_NAME: str = "PrintMate Operator"

    # Rate Limiting
    RATE_LIMIT_UPLOAD_PER_MINUTE: int = 10
    RATE_LIMIT_LOGIN_PER_MINUTE: int = 10
    RATE_LIMIT_ENABLED: bool = True

    # Agent health threshold
    AGENT_OFFLINE_THRESHOLD_SECONDS: int = 45

    @property
    def max_upload_size_bytes(self) -> int:
        return self.MAX_UPLOAD_SIZE_MB * 1024 * 1024

    @property
    def cors_origins_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @field_validator("SECRET_KEY")
    @classmethod
    def check_secret_length(cls, v: str) -> str:
        if len(v) < 16:
            raise ValueError("SECRET_KEY must be at least 16 characters")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
