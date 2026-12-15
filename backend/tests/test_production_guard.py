import os
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import (
    DEFAULT_BOOTSTRAP_SECRET,
    DEFAULT_INITIAL_ADMIN_PASSWORD,
    DEFAULT_SECRET_KEY,
    Settings,
    get_settings,
)
from app.services.auth_service import ensure_initial_admin
from scripts.seed_admin import seed_admin


STRONG_SECRET = "prod-secret-key-at-least-32-characters-long-999"
STRONG_BOOTSTRAP = "prod-bootstrap-secret-at-least-32-chars-long-888"
STRONG_PASSWORD = "RealShopOperatorPassword!2026"


def test_production_rejects_default_secret_key() -> None:
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        Settings(
            APP_ENV="production",
            DEBUG=False,
            SECRET_KEY=DEFAULT_SECRET_KEY,
            PRINTMATE_BOOTSTRAP_SECRET=STRONG_BOOTSTRAP,
            INITIAL_ADMIN_PASSWORD=STRONG_PASSWORD,
        )


def test_production_rejects_short_bootstrap_secret() -> None:
    with pytest.raises(ValidationError, match="PRINTMATE_BOOTSTRAP_SECRET"):
        Settings(
            APP_ENV="production",
            DEBUG=False,
            SECRET_KEY=STRONG_SECRET,
            PRINTMATE_BOOTSTRAP_SECRET="too-short-secret",
            INITIAL_ADMIN_PASSWORD=STRONG_PASSWORD,
        )


def test_production_rejects_default_admin_password_and_debug_true() -> None:
    with pytest.raises(ValidationError, match="INITIAL_ADMIN_PASSWORD"):
        Settings(
            APP_ENV="production",
            DEBUG=False,
            SECRET_KEY=STRONG_SECRET,
            PRINTMATE_BOOTSTRAP_SECRET=STRONG_BOOTSTRAP,
            INITIAL_ADMIN_PASSWORD=DEFAULT_INITIAL_ADMIN_PASSWORD,
        )

    with pytest.raises(ValidationError, match="DEBUG"):
        Settings(
            APP_ENV="production",
            DEBUG=True,
            SECRET_KEY=STRONG_SECRET,
            PRINTMATE_BOOTSTRAP_SECRET=STRONG_BOOTSTRAP,
            INITIAL_ADMIN_PASSWORD=STRONG_PASSWORD,
        )


def test_production_import_exits_nonzero_with_default_secret(tmp_path: Path) -> None:
    env = {
        **os.environ,
        "APP_ENV": "production",
        "DEBUG": "false",
        "SECRET_KEY": DEFAULT_SECRET_KEY,
        "PRINTMATE_BOOTSTRAP_SECRET": STRONG_BOOTSTRAP,
        "INITIAL_ADMIN_PASSWORD": STRONG_PASSWORD,
        "DATABASE_URL": f"sqlite:///{(tmp_path / 'prod_fail.db').as_posix()}",
    }
    proc = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=str(Path(__file__).resolve().parents[1]),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode != 0
    assert "SECRET_KEY" in proc.stderr


def test_production_strong_settings_pass_and_health_200(tmp_path: Path) -> None:
    s = Settings(
        APP_ENV="production",
        DEBUG=False,
        SECRET_KEY=STRONG_SECRET,
        PRINTMATE_BOOTSTRAP_SECRET=STRONG_BOOTSTRAP,
        INITIAL_ADMIN_PASSWORD=STRONG_PASSWORD,
    )
    assert s.APP_ENV == "production"

    env = {
        **os.environ,
        "APP_ENV": "production",
        "DEBUG": "false",
        "SECRET_KEY": STRONG_SECRET,
        "PRINTMATE_BOOTSTRAP_SECRET": STRONG_BOOTSTRAP,
        "INITIAL_ADMIN_PASSWORD": STRONG_PASSWORD,
        "DATABASE_URL": f"sqlite:///{(tmp_path / 'prod_ok.db').as_posix()}",
        "LOCAL_STORAGE_PATH": str(tmp_path / "storage"),
    }
    proc = subprocess.run(
        [
            sys.executable,
            "-c",
            "from fastapi.testclient import TestClient; from app.main import app; "
            "r = TestClient(app).get('/api/health'); assert r.status_code == 200, r.text; print(r.json())",
        ],
        cwd=str(Path(__file__).resolve().parents[1]),
        env=env,
        capture_output=True,
        text=True,
    )
    assert proc.returncode == 0, proc.stderr


def test_ensure_initial_admin_skips_default_and_seeds_strong(
    test_db_and_storage: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.models.enums import UserRole
    from app.models.user import User

    # Remove seeded admin from fixture to test fresh seeding
    test_db_and_storage.query(User).filter(User.role == UserRole.ADMIN).delete()
    test_db_and_storage.commit()

    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", DEFAULT_INITIAL_ADMIN_PASSWORD)
    get_settings.cache_clear()
    assert ensure_initial_admin(test_db_and_storage) is None

    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "shortpass")
    get_settings.cache_clear()
    assert ensure_initial_admin(test_db_and_storage) is None

    monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", STRONG_PASSWORD)
    get_settings.cache_clear()
    created = ensure_initial_admin(test_db_and_storage)
    assert created is not None
    assert created.role == UserRole.ADMIN
    get_settings.cache_clear()


def test_seed_admin_script_refuses_default_password() -> None:
    with pytest.raises(ValueError, match="must not be the default"):
        seed_admin(email="mom@shop.com", password=DEFAULT_INITIAL_ADMIN_PASSWORD)
    with pytest.raises(ValueError, match="at least 12"):
        seed_admin(email="mom@shop.com", password="too-short")
