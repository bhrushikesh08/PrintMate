from functools import lru_cache
from typing import List
from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "dev-only-insecure-secret-key-please-override-in-env-32chars"
DEFAULT_BOOTSTRAP_SECRET = "dev-agent-bootstrap-secret-change-me"
DEFAULT_INITIAL_ADMIN_PASSWORD = "ChangeMeStrongPassword123!"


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
    SECRET_KEY: str = Field(default=DEFAULT_SECRET_KEY)
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    AGENT_TOKEN_EXPIRE_MINUTES: int = 15
    PRINTMATE_BOOTSTRAP_SECRET: str = DEFAULT_BOOTSTRAP_SECRET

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
    INITIAL_ADMIN_PASSWORD: str = DEFAULT_INITIAL_ADMIN_PASSWORD
    INITIAL_ADMIN_NAME: str = "PrintMate Operator"

    # Rate Limiting & Proxy
    RATE_LIMIT_UPLOAD_PER_MINUTE: int = 10
    RATE_LIMIT_LOGIN_PER_MINUTE: int = 10
    RATE_LIMIT_REFRESH_PER_MINUTE: int = 20
    RATE_LIMIT_AGENT_REGISTER_PER_MINUTE: int = 20
    RATE_LIMIT_ENABLED: bool = True
    TRUST_PROXY_HEADERS: bool = False

    # Retention & Auth Cookie
    DOCUMENT_RETENTION_HOURS: int = 24
    REFRESH_COOKIE_SAMESITE: str = "auto"  # "auto", "lax", "none", or "strict"
    REFRESH_COOKIE_SECURE: str = "auto"  # "auto", "always", or "never"

    # Local Packaging & Embedded Agent
    FRONTEND_DIST_DIR: str = ""
    LOG_FILE: str = ""
    EMBEDDED_AGENT: bool = False
    AGENT_BACKEND_URL: str = "http://127.0.0.1:8000/api"

    # Agent health threshold & job lifecycle
    AGENT_OFFLINE_THRESHOLD_SECONDS: int = 45
    MAX_JOB_ATTEMPTS: int = 3
    STALE_CLAIM_SECONDS: int = 300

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

    @field_validator("APP_ENV")
    @classmethod
    def normalise_app_env(cls, v: str) -> str:
        value = v.strip().lower()
        if value in ("prod", "production"):
            return "production"
        if value in ("dev", "development", "test", "local"):
            return value
        raise ValueError(
            "APP_ENV must be one of: development, test, production"
        )

    @field_validator("REFRESH_COOKIE_SECURE")
    @classmethod
    def validate_refresh_cookie_secure(cls, v: str) -> str:
        value = v.strip().lower()
        if value in ("auto", "always", "never"):
            return value
        raise ValueError("REFRESH_COOKIE_SECURE must be one of: auto, always, never")

    @model_validator(mode="after")
    def validate_production_settings(self) -> "Settings":
        if self.APP_ENV.strip().lower() == "production":
            if len(self.SECRET_KEY) < 32 or self.SECRET_KEY == DEFAULT_SECRET_KEY:
                raise ValueError(
                    "SECRET_KEY must be at least 32 characters and not the default value when APP_ENV=production."
                )
            if (
                len(self.PRINTMATE_BOOTSTRAP_SECRET) < 32
                or self.PRINTMATE_BOOTSTRAP_SECRET == DEFAULT_BOOTSTRAP_SECRET
            ):
                raise ValueError(
                    "PRINTMATE_BOOTSTRAP_SECRET must be at least 32 characters and not the default value when APP_ENV=production."
                )
            if (
                len(self.INITIAL_ADMIN_PASSWORD) < 12
                or self.INITIAL_ADMIN_PASSWORD == DEFAULT_INITIAL_ADMIN_PASSWORD
            ):
                raise ValueError(
                    "INITIAL_ADMIN_PASSWORD must be at least 12 characters and not the default value when APP_ENV=production."
                )
            if self.DEBUG:
                raise ValueError("DEBUG must be false when APP_ENV=production.")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
