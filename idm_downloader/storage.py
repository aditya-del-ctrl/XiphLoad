"""JSON-based persistence for download tasks and application settings."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from .models import AppSettings, DownloadTask


class StorageManager:
    """Thread-safe JSON persistence for downloads and settings."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or (Path.home() / ".idm_downloader")
        self.base_dir.mkdir(parents=True, exist_ok=True)
        self.downloads_file = self.base_dir / "downloads.json"
        self.settings_file = self.base_dir / "settings.json"
        self._lock = threading.Lock()

    def load_settings(self) -> AppSettings:
        with self._lock:
            if not self.settings_file.exists():
                return AppSettings()
            try:
                data = json.loads(self.settings_file.read_text(encoding="utf-8"))
                return AppSettings.from_dict(data)
            except (json.JSONDecodeError, OSError, ValueError):
                return AppSettings()

    def save_settings(self, settings: AppSettings) -> None:
        with self._lock:
            self._atomic_write(self.settings_file, json.dumps(settings.to_dict(), indent=2))

    def load_tasks(self) -> list[DownloadTask]:
        with self._lock:
            if not self.downloads_file.exists():
                return []
            try:
                raw = json.loads(self.downloads_file.read_text(encoding="utf-8"))
                if not isinstance(raw, list):
                    return []
                return [DownloadTask.from_dict(item) for item in raw]
            except (json.JSONDecodeError, OSError, ValueError, KeyError):
                return []

    def save_tasks(self, tasks: list[DownloadTask]) -> None:
        with self._lock:
            payload = [task.to_dict() for task in tasks]
            self._atomic_write(self.downloads_file, json.dumps(payload, indent=2))

    @staticmethod
    def _atomic_write(target: Path, content: str) -> None:
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_text(content, encoding="utf-8")
        tmp.replace(target)
