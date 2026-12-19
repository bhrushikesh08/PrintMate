import importlib.util
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app


def _load_fresh_main_app(monkeypatch: pytest.MonkeyPatch, dist_dir: str):
    import app.main as orig_main

    monkeypatch.setenv("FRONTEND_DIST_DIR", dist_dir)
    get_settings.cache_clear()
    main_path = Path(__file__).resolve().parents[1] / "app" / "main.py"
    spec = importlib.util.spec_from_file_location("printmate_test_fresh_main", main_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.SessionLocal = orig_main.SessionLocal
    mod.engine = orig_main.engine
    return mod.app


def test_refresh_cookie_over_http_and_https(
    test_db_and_storage: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    try:
        # 1. Cookie over plain http (even with APP_ENV=production): no Secure, SameSite=lax
        monkeypatch.setenv("APP_ENV", "production")
        monkeypatch.setenv("DEBUG", "false")
        monkeypatch.setenv("SECRET_KEY", "test-prod-secret-key-at-least-32-chars")
        monkeypatch.setenv("PRINTMATE_BOOTSTRAP_SECRET", "test-prod-bootstrap-secret-32-chars")
        monkeypatch.setenv("INITIAL_ADMIN_PASSWORD", "StrongShopPass!2026")
        monkeypatch.setenv("REFRESH_COOKIE_SECURE", "auto")
        get_settings.cache_clear()

        with TestClient(app, base_url="http://testserver") as http_client:
            login_resp = http_client.post(
                "/api/auth/login",
                json={"username_or_email": "admin", "password": "AdminPass123!"},
            )
            assert login_resp.status_code == 200
            set_cookie = login_resp.headers.get("set-cookie", "")
            assert "printmate_refresh=" in set_cookie
            assert "secure" not in set_cookie.lower()
            assert "samesite=lax" in set_cookie.lower()

            refresh_resp = http_client.post("/api/auth/refresh")
            assert refresh_resp.status_code == 200
            assert refresh_resp.json()["access_token"]

        # 2. Cookie over https: Secure and SameSite=none present
        with TestClient(app, base_url="https://testserver") as https_client:
            login_https = https_client.post(
                "/api/auth/login",
                json={"username_or_email": "admin", "password": "AdminPass123!"},
            )
            assert login_https.status_code == 200
            set_cookie_https = login_https.headers.get("set-cookie", "")
            assert "printmate_refresh=" in set_cookie_https
            assert "secure" in set_cookie_https.lower()
            assert "samesite=none" in set_cookie_https.lower()

        # 3. REFRESH_COOKIE_SECURE=always over http forces Secure
        monkeypatch.setenv("REFRESH_COOKIE_SECURE", "always")
        get_settings.cache_clear()
        with TestClient(app, base_url="http://testserver") as forced_client:
            login_forced = forced_client.post(
                "/api/auth/login",
                json={"username_or_email": "admin", "password": "AdminPass123!"},
            )
            assert login_forced.status_code == 200
            set_cookie_forced = login_forced.headers.get("set-cookie", "")
            assert "secure" in set_cookie_forced.lower()
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_spa_serving_and_api_precedence(
    test_db_and_storage: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dist_dir = tmp_path / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>PrintMate SPA</body></html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('printmate');", encoding="utf-8")

    try:
        spa_app = _load_fresh_main_app(monkeypatch, str(dist_dir))
        with TestClient(spa_app) as c:
            r_admin = c.get("/admin")
            assert r_admin.status_code == 200
            assert "PrintMate SPA" in r_admin.text

            r_track = c.get("/track/PM-1")
            assert r_track.status_code == 200
            assert "PrintMate SPA" in r_track.text

            r_js = c.get("/assets/app.js")
            assert r_js.status_code == 200
            assert "console.log('printmate')" in r_js.text

            r_health = c.get("/api/health")
            assert r_health.status_code == 200
            assert r_health.json()["status"] == "ok"

            r_nope = c.get("/api/nope")
            assert r_nope.status_code == 404
            assert r_nope.headers["content-type"].startswith("application/json")
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()


def test_root_returns_404_when_no_dist_configured(
    test_db_and_storage: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing_dir = tmp_path / "missing_dist"
    try:
        no_spa_app = _load_fresh_main_app(monkeypatch, str(missing_dir))
        with TestClient(no_spa_app) as c:
            resp = c.get("/")
            assert resp.status_code == 404
    finally:
        monkeypatch.undo()
        get_settings.cache_clear()
