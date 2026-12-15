"""Purge stored PDF bytes for expired terminal orders.

Usage (from backend/):
    python -m scripts.purge_documents
"""
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.core.database import SessionLocal  # noqa: E402
from app.services.retention_service import purge_documents  # noqa: E402


def main() -> int:
    db = SessionLocal()
    try:
        count = purge_documents(db)
        print(f"Purged {count} expired document(s).")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    raise SystemExit(main())
