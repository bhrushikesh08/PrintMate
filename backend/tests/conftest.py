import os
from pathlib import Path
from typing import Generator

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

# Set test environment before importing app modules
os.environ["APP_ENV"] = "test"
os.environ["SECRET_KEY"] = "test-secret-key-for-pytest-at-least-32-chars"
os.environ["PRINTMATE_BOOTSTRAP_SECRET"] = "test-bootstrap-secret-123"
os.environ["RATE_LIMIT_ENABLED"] = "false"

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.security import hash_password
from app.main import app
from app.models.enums import UserRole
from app.models.user import User


@pytest.fixture(scope="function")
def test_db_and_storage(tmp_path: Path) -> Generator[Session, None, None]:
    db_file = tmp_path / "test_printmate.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    os.environ["DATABASE_URL"] = f"sqlite:///{db_file.as_posix()}"
    os.environ["LOCAL_STORAGE_PATH"] = storage_dir.as_posix()
    os.environ["STORAGE_BACKEND"] = "local"
    get_settings.cache_clear()

    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
        future=True,
    )
    TestingSessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    # Create admin and customer test users
    admin = User(
        email="admin@printmate.local",
        username="admin",
        password_hash=hash_password("AdminPass123!"),
        full_name="Mother Operator",
        role=UserRole.ADMIN,
        is_active=True,
    )
    customer_user = User(
        email="customer@printmate.local",
        username="customer1",
        password_hash=hash_password("CustPass123!"),
        full_name="Sample Customer",
        role=UserRole.CUSTOMER,
        is_active=True,
    )
    db.add_all([admin, customer_user])
    db.commit()

    def override_get_db() -> Generator[Session, None, None]:
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    import app.main as main_mod

    orig_session_local = main_mod.SessionLocal
    orig_engine = main_mod.engine
    main_mod.SessionLocal = TestingSessionLocal
    main_mod.engine = engine

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield db
    finally:
        app.dependency_overrides.clear()
        main_mod.SessionLocal = orig_session_local
        main_mod.engine = orig_engine
        db.close()
        engine.dispose()


@pytest.fixture(scope="function")
def client(test_db_and_storage: Session) -> Generator[TestClient, None, None]:
    with TestClient(app) as c:
        yield c


def make_sample_pdf(num_pages: int = 3, text_prefix: str = "PrintMate Test Page") -> bytes:
    doc = fitz.open()
    for i in range(1, num_pages + 1):
        page = doc.new_page(width=595, height=842)  # A4
        page.insert_text((72, 100), f"{text_prefix} {i} of {num_pages}", fontsize=16)
    data = doc.tobytes()
    doc.close()
    return data
