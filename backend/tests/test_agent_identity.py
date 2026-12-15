import sys
from pathlib import Path

from fastapi.testclient import TestClient

DESKTOP_AGENT_ROOT = Path(__file__).resolve().parents[2] / "desktop-agent"
if str(DESKTOP_AGENT_ROOT) not in sys.path:
    sys.path.insert(0, str(DESKTOP_AGENT_ROOT))

from agent.config import AgentConfig  # noqa: E402
from communication.client import BackendClient  # noqa: E402


def _admin_headers(client: TestClient) -> dict[str, str]:
    resp = client.post(
        "/api/auth/login",
        json={"username_or_email": "admin", "password": "AdminPass123!"},
    )
    assert resp.status_code == 200
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_agent_per_device_enrollment_and_admin_reset(
    client: TestClient, tmp_path: Path
) -> None:
    base_payload = {
        "device_identifier": "shop-pc-epson-01",
        "name": "Home Shop PC",
        "hostname": "SHOP-PC",
        "os_version": "Windows 11",
        "agent_version": "1.0.0",
    }

    # 1. First register with bootstrap_secret issues per-device enrollment_secret
    r1 = client.post(
        "/api/agent/register",
        json={**base_payload, "bootstrap_secret": "test-bootstrap-secret-123"},
    )
    assert r1.status_code == 200
    body1 = r1.json()
    agent_id = body1["agent_id"]
    enrollment_secret = body1["enrollment_secret"]
    assert enrollment_secret and len(enrollment_secret) >= 32

    # 2. Re-registering with bootstrap_secret alone gets 409, no tokens reissued
    r_boot_again = client.post(
        "/api/agent/register",
        json={**base_payload, "bootstrap_secret": "test-bootstrap-secret-123"},
    )
    assert r_boot_again.status_code == 409
    assert "access_token" not in r_boot_again.json()

    # 3. Re-registering with wrong enrollment_secret gets 401
    r_wrong = client.post(
        "/api/agent/register",
        json={**base_payload, "enrollment_secret": "wrong-device-secret-123456"},
    )
    assert r_wrong.status_code == 401

    # 4. Re-registering with valid enrollment_secret succeeds (200 with tokens)
    r_ok = client.post(
        "/api/agent/register",
        json={**base_payload, "enrollment_secret": enrollment_secret},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["access_token"]
    assert r_ok.json()["enrollment_secret"] is None

    # 5. Admin resets enrollment -> clears old secret & issues one-time pairing code
    admin_hdrs = _admin_headers(client)
    reset_resp = client.post(
        f"/api/admin/agents/{agent_id}/reset-enrollment",
        headers=admin_hdrs,
    )
    assert reset_resp.status_code == 200
    pairing_code = reset_resp.json()["pairing_code"]

    # Old enrollment secret is now invalidated
    r_old_secret = client.post(
        "/api/agent/register",
        json={**base_payload, "enrollment_secret": enrollment_secret},
    )
    assert r_old_secret.status_code == 401

    # 6. Register with pairing code succeeds and issues new enrollment_secret
    r_code = client.post(
        "/api/agent/register",
        json={**base_payload, "pairing_code": pairing_code},
    )
    assert r_code.status_code == 200
    new_secret = r_code.json()["enrollment_secret"]
    assert new_secret and new_secret != enrollment_secret

    # 7. Reusing the same pairing code gets 409
    r_reuse = client.post(
        "/api/agent/register",
        json={**base_payload, "pairing_code": pairing_code},
    )
    assert r_reuse.status_code == 409

    # 8. Desktop BackendClient stores enrollment secret and uses it on subsequent register
    secret_file = tmp_path / ".printmate_agent_secret"
    cfg = AgentConfig(
        PRINTMATE_BACKEND_URL="http://testserver/api",
        PRINTMATE_DEVICE_ID="client-persisted-pc",
        PRINTMATE_BOOTSTRAP_SECRET="test-bootstrap-secret-123",
        PRINTMATE_SECRET_FILE=str(secret_file),
    )
    bc = BackendClient(cfg, http_client=client)
    bc.register()
    assert secret_file.exists()
    saved_secret = secret_file.read_text(encoding="utf-8").strip()
    assert len(saved_secret) >= 32

    # Second client with same secret file re-registers via enrollment_secret (not bootstrap)
    bc2 = BackendClient(cfg, http_client=client)
    bc2.register()
    assert bc2.access_token
