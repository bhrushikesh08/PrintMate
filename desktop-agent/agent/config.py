import socket
import uuid
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_device_id() -> str:
    id_file = Path.home() / ".printmate_device_id"
    if id_file.exists():
        val = id_file.read_text(encoding="utf-8").strip()
        if val:
            return val
    generated = f"{socket.gethostname().lower()}-{uuid.uuid4().hex[:8]}"
    try:
        id_file.write_text(generated, encoding="utf-8")
    except OSError:
        pass
    return generated


class AgentConfig(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    PRINTMATE_BACKEND_URL: str = "http://localhost:8000/api"
    PRINTMATE_AGENT_NAME: str = "Home-Shop-Epson-PC"
    PRINTMATE_DEVICE_ID: str = Field(default_factory=_default_device_id)
    PRINTMATE_BOOTSTRAP_SECRET: str = "dev-agent-bootstrap-secret-change-me"
    PRINTMATE_POLL_INTERVAL_SECONDS: float = 4.0
    PRINTMATE_HEARTBEAT_INTERVAL_SECONDS: float = 15.0
    PRINTMATE_TEMP_DIR: str = "./temp_jobs"
    PRINTMATE_SELECTED_PRINTER: str = ""
    PRINTMATE_AGENT_VERSION: str = "1.0.0"
    PRINTMATE_VERIFY_TLS: bool = True
    PRINTMATE_SECRET_FILE: str = Field(
        default_factory=lambda: str(Path.home() / ".printmate_agent_secret")
    )

    @property
    def temp_path(self) -> Path:
        path = Path(self.PRINTMATE_TEMP_DIR).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def secret_path(self) -> Path:
        return Path(self.PRINTMATE_SECRET_FILE).expanduser().resolve()
