import os
import platform
import socket
from pathlib import Path
from typing import Any, Dict, List, Optional

import httpx

from agent.config import AgentConfig
from printing.base import PrinterDeviceInfo


class BackendClient:
    def __init__(
        self,
        config: AgentConfig,
        http_client: Optional[httpx.Client] = None,
    ) -> None:
        self.config = config
        self.base_url = config.PRINTMATE_BACKEND_URL.rstrip("/")
        self.client = http_client or httpx.Client(
            timeout=20.0, verify=config.PRINTMATE_VERIFY_TLS
        )
        self.access_token: Optional[str] = None
        self.refresh_token: Optional[str] = None
        self.agent_id: Optional[str] = None

    def _auth_headers(self) -> Dict[str, str]:
        if not self.access_token:
            raise RuntimeError("Agent is not authenticated.")
        return {"Authorization": f"Bearer {self.access_token}"}

    def _load_enrollment_secret(self) -> Optional[str]:
        path = self.config.secret_path
        if not path.exists():
            return None
        try:
            secret = path.read_text(encoding="utf-8").strip()
            return secret or None
        except OSError:
            return None

    def _save_enrollment_secret(self, secret: str) -> None:
        path = self.config.secret_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(secret, encoding="utf-8")
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass

    def register(self) -> None:
        payload: Dict[str, Any] = {
            "device_identifier": self.config.PRINTMATE_DEVICE_ID,
            "name": self.config.PRINTMATE_AGENT_NAME,
            "hostname": socket.gethostname(),
            "os_version": f"{platform.system()} {platform.release()}",
            "agent_version": self.config.PRINTMATE_AGENT_VERSION,
        }
        stored_secret = self._load_enrollment_secret()
        if stored_secret:
            payload["enrollment_secret"] = stored_secret
        else:
            payload["bootstrap_secret"] = self.config.PRINTMATE_BOOTSTRAP_SECRET

        resp = self.client.post(f"{self.base_url}/agent/register", json=payload)
        resp.raise_for_status()
        data = resp.json()
        self.agent_id = data["agent_id"]
        self.access_token = data["access_token"]
        self.refresh_token = data["refresh_token"]
        if data.get("enrollment_secret"):
            self._save_enrollment_secret(str(data["enrollment_secret"]))

    def refresh(self) -> None:
        if not self.refresh_token:
            self.register()
            return
        resp = self.client.post(
            f"{self.base_url}/agent/refresh",
            json={
                "device_identifier": self.config.PRINTMATE_DEVICE_ID,
                "refresh_token": self.refresh_token,
            },
        )
        if resp.status_code == 401:
            self.register()
            return
        resp.raise_for_status()
        data = resp.json()
        self.access_token = data["access_token"]
        self.refresh_token = data["refresh_token"]

    def _request_with_auth(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        if not self.access_token:
            self.register()
        url = f"{self.base_url}{path}"
        headers = {**self._auth_headers(), **kwargs.pop("headers", {})}
        resp = self.client.request(method, url, headers=headers, **kwargs)
        if resp.status_code == 401:
            self.refresh()
            headers["Authorization"] = f"Bearer {self.access_token}"
            resp = self.client.request(method, url, headers=headers, **kwargs)
        return resp

    def send_heartbeat(self, pending_local_jobs: int = 0) -> Dict[str, Any]:
        resp = self._request_with_auth(
            "POST",
            "/agent/heartbeat",
            json={
                "hostname": socket.gethostname(),
                "agent_version": self.config.PRINTMATE_AGENT_VERSION,
                "pending_local_jobs": pending_local_jobs,
            },
        )
        resp.raise_for_status()
        return resp.json()

    def report_printers(
        self, printers: List[PrinterDeviceInfo], selected_printer_name: str
    ) -> List[Dict[str, Any]]:
        payload = {
            "printers": [
                {
                    "name": p.name,
                    "driver_name": p.driver_name,
                    "port_name": p.port_name,
                    "is_selected": (p.name == selected_printer_name),
                    "is_default": p.is_default,
                    "status": p.status.value,
                    "status_detail": p.status_detail,
                    "supports_color": p.supports_color,
                    "supports_duplex": p.supports_duplex,
                    "supported_paper_sizes": p.supported_paper_sizes,
                    "raw_capabilities": p.raw_capabilities,
                }
                for p in printers
            ]
        }
        resp = self._request_with_auth("POST", "/agent/printer/status", json=payload)
        resp.raise_for_status()
        return resp.json()

    def poll_next_job(self) -> Optional[Dict[str, Any]]:
        resp = self._request_with_auth("GET", "/agent/jobs/next")
        resp.raise_for_status()
        data = resp.json()
        if not data.get("has_job"):
            return None
        return data["job"]

    def download_job_pdf(self, job_id: str, claim_token: str, dest_path: Path) -> Path:
        resp = self._request_with_auth(
            "GET",
            f"/agent/jobs/{job_id}/document",
            headers={"X-Claim-Token": claim_token},
        )
        resp.raise_for_status()
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        dest_path.write_bytes(resp.content)
        return dest_path

    def acknowledge_job(
        self,
        job_id: str,
        claim_token: str,
        printer_name: Optional[str],
        spooler_job_id: Optional[int],
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = self._request_with_auth(
            "POST",
            f"/agent/jobs/{job_id}/acknowledge",
            json={
                "claim_token": claim_token,
                "printer_name": printer_name,
                "spooler_job_id": spooler_job_id,
                "note": note,
            },
        )
        resp.raise_for_status()
        return resp.json()

    def update_job_status(
        self,
        job_id: str,
        claim_token: str,
        status_value: str,
        spooler_job_id: Optional[int] = None,
        error_code: Optional[str] = None,
        error_message: Optional[str] = None,
        note: Optional[str] = None,
    ) -> Dict[str, Any]:
        resp = self._request_with_auth(
            "POST",
            f"/agent/jobs/{job_id}/status",
            json={
                "claim_token": claim_token,
                "status": status_value,
                "spooler_job_id": spooler_job_id,
                "error_code": error_code,
                "error_message": error_message,
                "note": note,
            },
        )
        resp.raise_for_status()
        return resp.json()
