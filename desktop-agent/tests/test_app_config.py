import os
from pathlib import Path

import pytest

from app_config import ensure_defaults, load_config, save_config
from app_paths import config_file, data_dir, db_file, log_file, storage_dir, temp_dir


def test_ensure_defaults_isolated_to_data_dir_and_idempotent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    work_dir = tmp_path / "cwd"
    work_dir.mkdir()
    data_root = tmp_path / "printmate_data"

    monkeypatch.setenv("PRINTMATE_DATA_DIR", str(data_root))
    monkeypatch.chdir(work_dir)

    assert data_dir() == data_root.resolve()
    assert db_file().parent == data_root.resolve()
    assert storage_dir().is_dir()
    assert temp_dir().is_dir()
    assert log_file().parent.is_dir()

    cfg1 = ensure_defaults()
    assert config_file().is_file()
    assert len(cfg1["secret_key"]) == 64
    assert len(cfg1["bootstrap_secret"]) == 64
    assert cfg1["device_id"]
    assert cfg1["port"] == 8000
    assert cfg1["first_run_complete"] is False

    # Nothing written in current working directory
    assert list(work_dir.iterdir()) == []

    # Second call does not regenerate secrets
    cfg2 = ensure_defaults()
    assert cfg2["secret_key"] == cfg1["secret_key"]
    assert cfg2["bootstrap_secret"] == cfg1["bootstrap_secret"]
    assert cfg2["device_id"] == cfg1["device_id"]

    # save_config round-trips cleanly
    cfg2["port"] = 8080
    cfg2["first_run_complete"] = True
    save_config(cfg2)
    loaded = load_config()
    assert loaded["port"] == 8080
    assert loaded["first_run_complete"] is True
