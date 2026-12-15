"""Create an administrator account without using insecure default credentials.

Usage (from backend/):
    python -m scripts.seed_admin --email mother@shop.com --password "MyStrongShopPassword!"
"""
import argparse
import sys
from pathlib import Path

from sqlalchemy import select

# Ensure backend root is importable when invoked directly as python scripts/seed_admin.py
BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import DEFAULT_INITIAL_ADMIN_PASSWORD  # noqa: E402
from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.core.security import hash_password  # noqa: E402
from app.models.enums import UserRole  # noqa: E402
from app.models.user import User  # noqa: E402


def seed_admin(
    email: str,
    password: str,
    username: str = "admin",
    full_name: str = "PrintMate Operator",
) -> User:
    clean_email = email.strip().lower()
    if not clean_email or "@" not in clean_email:
        raise ValueError("A valid admin email is required.")
    if len(password) < 12 or password == DEFAULT_INITIAL_ADMIN_PASSWORD:
        raise ValueError(
            "Password must be at least 12 characters and must not be the default INITIAL_ADMIN_PASSWORD."
        )

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        existing = db.execute(
            select(User).where(User.email == clean_email)
        ).scalar_one_or_none()
        if existing:
            raise ValueError(f"User with email '{clean_email}' already exists.")

        user = User(
            email=clean_email,
            username=username.strip().lower(),
            password_hash=hash_password(password),
            full_name=full_name.strip(),
            role=UserRole.ADMIN,
            is_active=True,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
        return user
    finally:
        db.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Seed a PrintMate admin user.")
    parser.add_argument("--email", required=True, help="Admin email address")
    parser.add_argument("--password", required=True, help="Strong admin password (>= 12 chars)")
    parser.add_argument("--username", default="admin", help="Admin username (default: admin)")
    parser.add_argument("--full-name", default="PrintMate Operator", help="Display name")
    args = parser.parse_args()

    try:
        user = seed_admin(
            email=args.email,
            password=args.password,
            username=args.username,
            full_name=args.full_name,
        )
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    print(f"Created admin user: {user.email} (username={user.username})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
