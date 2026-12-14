from fastapi.testclient import TestClient


def test_admin_login_and_rbac(client: TestClient) -> None:
    # Unauthenticated admin route fails
    r = client.get("/api/admin/dashboard")
    assert r.status_code == 401

    # Customer cannot access admin dashboard
    cust_login = client.post(
        "/api/auth/login",
        json={"username_or_email": "customer1", "password": "CustPass123!"},
    )
    assert cust_login.status_code == 200
    cust_token = cust_login.json()["access_token"]

    r_forbidden = client.get(
        "/api/admin/dashboard",
        headers={"Authorization": f"Bearer {cust_token}"},
    )
    assert r_forbidden.status_code == 403

    # Admin login succeeds
    admin_login = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin@printmate.local", "password": "AdminPass123!"},
    )
    assert admin_login.status_code == 200
    body = admin_login.json()
    assert body["user"]["role"] == "ADMIN"

    # Refresh token works
    refresh_resp = client.post(
        "/api/auth/refresh",
        json={"refresh_token": body["refresh_token"]},
    )
    assert refresh_resp.status_code == 200
    assert refresh_resp.json()["access_token"]

    # Admin can access dashboard
    dash = client.get(
        "/api/admin/dashboard",
        headers={"Authorization": f"Bearer {body['access_token']}"},
    )
    assert dash.status_code == 200
    assert dash.json()["printer_status"]["indicator"] == "AGENT_DISCONNECTED"


def test_invalid_login_rejected(client: TestClient) -> None:
    r = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "WrongPassword!"},
    )
    assert r.status_code == 401
