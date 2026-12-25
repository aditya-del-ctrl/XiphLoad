"""Data models, enums, and formatting helpers for the download manager."""

from __future__ import annotations

import mimetypes
import os
import re
import time
import uuid
from dataclasses import dataclass, field, asdict
from enum import Enum
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse


class DownloadStatus(str, Enum):
    """Lifecycle states of a download task."""

    QUEUED = "Queued"
    CONNECTING = "Connecting"
    DOWNLOADING = "Downloading"
    PAUSED = "Paused"
    COMPLETED = "Completed"
    ERROR = "Error"
    CANCELLED = "Cancelled"


class DownloadCategory(str, Enum):
    """IDM-style file categories."""

    PROGRAMS = "Programs"
    COMPRESSED = "Compressed"
    VIDEOS = "Videos"
    MUSIC = "Music"
    IMAGES = "Images"
    DOCUMENTS = "Documents"
    OTHER = "Other"


CATEGORY_EXTENSIONS: dict[DownloadCategory, set[str]] = {
    DownloadCategory.PROGRAMS: {
        ".exe", ".msi", ".dmg", ".pkg", ".deb", ".rpm", ".appimage", ".apk", ".bat", ".sh",
    },
    DownloadCategory.COMPRESSED: {
        ".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz", ".iso", ".tgz",
    },
    DownloadCategory.VIDEOS: {
        ".mp4", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm", ".m4v", ".mpeg", ".mpg",
    },
    DownloadCategory.MUSIC: {
        ".mp3", ".flac", ".wav", ".aac", ".ogg", ".m4a", ".wma", ".opus",
    },
    DownloadCategory.IMAGES: {
        ".png", ".jpg", ".jpeg", ".gif", ".webp", ".avif", ".svg", ".bmp", ".ico", ".tiff", ".heic",
    },
    DownloadCategory.DOCUMENTS: {
        ".pdf", ".doc", ".docx", ".xls", ".xlsx", ".ppt", ".pptx", ".txt", ".csv", ".md", ".epub",
    },
}


def detect_category(filename: str) -> DownloadCategory:
    """Infer an IDM category from a filename's extension."""
    ext = Path(filename).suffix.lower()
    for category, extensions in CATEGORY_EXTENSIONS.items():
        if ext in extensions:
            return category
    return DownloadCategory.OTHER


def sanitize_filename(name: str) -> str:
    """Remove characters illegal on Windows/POSIX filesystems."""
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip().strip(".")
    return cleaned or "download.bin"


def extract_filename_from_cd(content_disposition: str | None) -> str | None:
    """Extract filename from a Content-Disposition HTTP header."""
    if not content_disposition:
        return None
    # RFC 5987 filename*=UTF-8''...
    match_ext = re.search(r"filename\*\s*=\s*(?:UTF-8''|utf-8'')([^;]+)", content_disposition)
    if match_ext:
        return sanitize_filename(unquote(match_ext.group(1).strip().strip('"')))
    match_std = re.search(r'filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\s]+)', content_disposition)
    if match_std:
        raw = match_std.group(1) or match_std.group(2)
        return sanitize_filename(unquote(raw.strip()))
    return None


def extract_filename_from_url(url: str) -> str:
    """Fallback filename extraction from a URL path."""
    parsed = urlparse(url)
    basename = os.path.basename(unquote(parsed.path))
    if basename:
        return sanitize_filename(basename)
    return "download.bin"


CONTENT_TYPE_EXTENSIONS: dict[str, str] = {
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/x-matroska": ".mkv",
    "video/x-msvideo": ".avi",
    "video/quicktime": ".mov",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/webm": ".weba",
    "audio/ogg": ".ogg",
    "audio/flac": ".flac",
    "audio/wav": ".wav",
    "application/zip": ".zip",
    "application/x-zip-compressed": ".zip",
    "application/x-rar-compressed": ".rar",
    "application/vnd.rar": ".rar",
    "application/x-7z-compressed": ".7z",
    "application/x-tar": ".tar",
    "application/gzip": ".gz",
    "application/pdf": ".pdf",
    "application/x-msdownload": ".exe",
    "application/vnd.android.package-archive": ".apk",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/avif": ".avif",
    "image/svg+xml": ".svg",
    "image/bmp": ".bmp",
    "image/x-icon": ".ico",
    "image/vnd.microsoft.icon": ".ico",
    "image/tiff": ".tiff",
    "image/heic": ".heic",
}


def ensure_filename_extension(
    filename: str,
    content_type: str = "",
    url: str = "",
) -> str:
    """Append an appropriate extension if filename has none, using Content-Type or URL."""
    if Path(filename).suffix:
        return filename

    mime = content_type.split(";")[0].strip().lower()
    qs = parse_qs(urlparse(url).query) if url else {}

    # Check direct format/ext query params used by image CDNs (e.g. ?format=png, ?fm=jpg)
    for fmt_key in ("format", "fm", "ext"):
        if fmt_key in qs and qs[fmt_key]:
            raw_ext = qs[fmt_key][0].strip().lower().lstrip(".")
            if raw_ext in ("jpg", "jpeg", "png", "gif", "webp", "avif", "svg", "bmp", "mp4", "webm"):
                return f"{filename}.{raw_ext}"

    if (not mime or mime in ("application/octet-stream", "text/html")) and qs:
        for key in ("mime", "type", "content_type"):
            if key in qs and qs[key]:
                mime = unquote(qs[key][0]).split(";")[0].strip().lower()
                break

    ext = CONTENT_TYPE_EXTENSIONS.get(mime)
    if not ext and mime and mime != "application/octet-stream":
        ext = mimetypes.guess_extension(mime) or ""
        if ext == ".jpe":
            ext = ".jpg"

    if ext:
        return f"{filename}{ext}"
    return filename


def format_bytes(num_bytes: int | float | None) -> str:
    """Format byte count into human-readable units."""
    if num_bytes is None or num_bytes < 0:
        return "Unknown"
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if value < 1024.0 or unit == "TB":
            return f"{value:.2f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{value:.2f} TB"


def format_speed(bytes_per_sec: float) -> str:
    """Format transfer rate in bytes/sec."""
    if bytes_per_sec <= 0:
        return "0 B/s"
    return f"{format_bytes(bytes_per_sec)}/s"


def format_eta(seconds: float | None) -> str:
    """Format remaining seconds as HH:MM:SS or MM:SS."""
    if seconds is None or seconds < 0 or seconds == float("inf"):
        return "--:--"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours:d}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


@dataclass
class SegmentInfo:
    """Represents a single byte-range connection segment."""

    index: int
    start_byte: int
    end_byte: int  # Inclusive; -1 means unknown total size (single stream)
    downloaded_bytes: int = 0
    status: str = "Pending"  # Pending | Downloading | Paused | Completed | Error
    speed_bps: float = 0.0

    @property
    def total_bytes(self) -> int:
        if self.end_byte < 0:
            return 0
        return max(0, self.end_byte - self.start_byte + 1)

    @property
    def current_offset(self) -> int:
        return self.start_byte + self.downloaded_bytes

    @property
    def is_finished(self) -> bool:
        if self.end_byte < 0:
            return self.status == "Completed"
        return self.downloaded_bytes >= self.total_bytes

    @property
    def progress(self) -> float:
        total = self.total_bytes
        if total <= 0:
            return 1.0 if self.status == "Completed" else 0.0
        return min(1.0, self.downloaded_bytes / total)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> SegmentInfo:
        return cls(
            index=int(data["index"]),
            start_byte=int(data["start_byte"]),
            end_byte=int(data["end_byte"]),
            downloaded_bytes=int(data.get("downloaded_bytes", 0)),
            status=str(data.get("status", "Pending")),
            speed_bps=float(data.get("speed_bps", 0.0)),
        )


def create_segments(
    total_size: int,
    num_connections: int,
    supports_range: bool,
    min_chunk_size: int = 262_144,
) -> list[SegmentInfo]:
    """Partition total_size into balanced byte-range segments."""
    if not supports_range or total_size <= 0:
        end_byte = total_size - 1 if total_size > 0 else -1
        return [SegmentInfo(index=0, start_byte=0, end_byte=end_byte)]

    # Cap connections so each segment is at least min_chunk_size
    effective_conns = max(1, min(num_connections, total_size // min_chunk_size or 1))
    if effective_conns == 1:
        return [SegmentInfo(index=0, start_byte=0, end_byte=total_size - 1)]

    chunk = total_size // effective_conns
    segments: list[SegmentInfo] = []
    start = 0
    for idx in range(effective_conns):
        end = (start + chunk - 1) if idx < effective_conns - 1 else (total_size - 1)
        segments.append(SegmentInfo(index=idx, start_byte=start, end_byte=end))
        start = end + 1
    return segments


@dataclass
class DownloadTask:
    """Represents a single download item managed by the engine and UI."""

    url: str
    filename: str
    save_dir: str
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:12])
    category: DownloadCategory = DownloadCategory.OTHER
    total_size: int = -1  # -1 = unknown
    downloaded_size: int = 0
    status: DownloadStatus = DownloadStatus.QUEUED
    supports_range: bool = False
    num_connections: int = 16
    segments: list[SegmentInfo] = field(default_factory=list)
    speed_bps: float = 0.0
    eta_seconds: float | None = None
    error_message: str = ""
    created_at: float = field(default_factory=time.time)
    completed_at: float | None = None
    etag: str = ""
    last_modified: str = ""
    quality_format: str = "max"

    def __post_init__(self) -> None:
        if not isinstance(self.category, DownloadCategory):
            self.category = DownloadCategory(self.category)
        if not isinstance(self.status, DownloadStatus):
            self.status = DownloadStatus(self.status)

    @property
    def target_path(self) -> Path:
        return Path(self.save_dir) / self.filename

    @property
    def part_path(self) -> Path:
        return Path(self.save_dir) / f"{self.filename}.idm.part"

    @property
    def progress_percent(self) -> float:
        if self.status == DownloadStatus.COMPLETED:
            return 100.0
        if self.total_size <= 0:
            return 0.0
        return min(100.0, (self.downloaded_size / self.total_size) * 100.0)

    def recalculate_downloaded(self) -> int:
        if self.segments:
            self.downloaded_size = sum(seg.downloaded_bytes for seg in self.segments)
        return self.downloaded_size

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "url": self.url,
            "filename": self.filename,
            "save_dir": self.save_dir,
            "category": self.category.value,
            "total_size": self.total_size,
            "downloaded_size": self.downloaded_size,
            "status": self.status.value,
            "supports_range": self.supports_range,
            "num_connections": self.num_connections,
            "segments": [s.to_dict() for s in self.segments],
            "error_message": self.error_message,
            "created_at": self.created_at,
            "completed_at": self.completed_at,
            "etag": self.etag,
            "last_modified": self.last_modified,
            "quality_format": self.quality_format,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> DownloadTask:
        status = DownloadStatus(data.get("status", DownloadStatus.PAUSED.value))
        # Recover interrupted active downloads as Paused on startup
        if status in (DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING):
            status = DownloadStatus.PAUSED
        segments = [SegmentInfo.from_dict(s) for s in data.get("segments", [])]
        for seg in segments:
            if seg.status == "Downloading":
                seg.status = "Paused"
            seg.speed_bps = 0.0
        return cls(
            id=str(data["id"]),
            url=str(data["url"]),
            filename=str(data["filename"]),
            save_dir=str(data["save_dir"]),
            category=DownloadCategory(data.get("category", DownloadCategory.OTHER.value)),
            total_size=int(data.get("total_size", -1)),
            downloaded_size=int(data.get("downloaded_size", 0)),
            status=status,
            supports_range=bool(data.get("supports_range", False)),
            num_connections=int(data.get("num_connections", 8)),
            segments=segments,
            error_message=str(data.get("error_message", "")),
            created_at=float(data.get("created_at", time.time())),
            completed_at=data.get("completed_at"),
            etag=str(data.get("etag", "")),
            last_modified=str(data.get("last_modified", "")),
            quality_format=str(data.get("quality_format", "max")),
        )


@dataclass
class AppSettings:
    """User-configurable application settings."""

    default_save_dir: str = field(default_factory=lambda: str(Path.home() / "Downloads"))
    max_connections: int = 16
    max_concurrent_downloads: int = 3
    speed_limit_kbps: int = 0  # 0 = unlimited
    clipboard_monitoring: bool = False
    auto_categorize: bool = True
    theme: str = "cyberpunk"  # "cyberpunk" | "light_glass"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppSettings:
        theme = str(data.get("theme", "cyberpunk"))
        if theme not in ("cyberpunk", "light_glass"):
            theme = "cyberpunk"
        return cls(
            default_save_dir=str(data.get("default_save_dir", str(Path.home() / "Downloads"))),
            max_connections=max(1, min(32, int(data.get("max_connections", 16)))),
            max_concurrent_downloads=max(1, min(10, int(data.get("max_concurrent_downloads", 3)))),
            speed_limit_kbps=max(0, int(data.get("speed_limit_kbps", 0))),
            clipboard_monitoring=bool(data.get("clipboard_monitoring", False)),
            auto_categorize=bool(data.get("auto_categorize", True)),
            theme=theme,
        )
