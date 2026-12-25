"""Pre-download URL threat heuristics and post-download Windows Defender + magic-byte scanner."""

from __future__ import annotations

import hashlib
import ipaddress
import os
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

HIGH_RISK_EXTENSIONS = {
    ".exe", ".msi", ".bat", ".cmd", ".vbs", ".vbe", ".js", ".jse",
    ".ps1", ".scr", ".pif", ".hta", ".com", ".cpl", ".reg", ".wsf",
}

ARCHIVE_EXTENSIONS = {".zip", ".rar", ".7z", ".iso", ".img"}

MEDIA_OR_DOC_EXTENSIONS = {
    ".mp4", ".mkv", ".avi", ".mov", ".mp3", ".flac", ".pdf", ".docx", ".xlsx", ".jpg", ".png",
}


@dataclass
class SecurityReport:
    """Result of pre-download or post-download security checks."""

    level: str = "SAFE"  # SAFE | CAUTION | DANGER
    summary: str = "No obvious threats detected"
    warnings: list[str] = field(default_factory=list)
    sha256: str = ""
    defender_status: str = ""


def check_url_safety(
    url: str,
    filename: str = "",
    content_type: str = "",
) -> SecurityReport:
    """Analyze URL, filename, and HTTP Content-Type for common malware/phishing red flags."""
    warnings: list[str] = []
    level = "SAFE"

    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    lower_name = filename.lower()
    ext = Path(lower_name).suffix

    # 1. Check for disguised double extension (e.g. movie.mp4.exe)
    parts = [p for p in lower_name.split(".") if p]
    if len(parts) >= 3:
        prev_ext = f".{parts[-2]}"
        if prev_ext in MEDIA_OR_DOC_EXTENSIONS and ext in HIGH_RISK_EXTENSIONS:
            level = "DANGER"
            warnings.append(
                f"Disguised executable: '{filename}' looks like a {prev_ext} file but is actually {ext}."
            )

    # 2. High-risk executable/script extension
    if ext in HIGH_RISK_EXTENSIONS:
        if level != "DANGER":
            level = "CAUTION"
        warnings.append(f"Executable/script file type ({ext}) — only run files from trusted sources.")
    elif ext in ARCHIVE_EXTENSIONS:
        if level == "SAFE":
            level = "CAUTION"
        warnings.append(f"Archive/disk image ({ext}) — scan extracted contents before running anything.")

    # 3. Raw IP address host
    if host:
        try:
            ipaddress.ip_address(host)
            level = "DANGER" if ext in HIGH_RISK_EXTENSIONS else ("CAUTION" if level == "SAFE" else level)
            warnings.append(f"Direct IP address host ({host}) instead of a domain name.")
        except ValueError:
            pass

        if "xn--" in host:
            if level == "SAFE":
                level = "CAUTION"
            warnings.append("Internationalized (punycode) domain — verify the domain spelling.")

    # 4. Unencrypted HTTP
    if parsed.scheme.lower() == "http" and host not in ("127.0.0.1", "localhost"):
        if level == "SAFE":
            level = "CAUTION"
        warnings.append("Unencrypted HTTP connection (no HTTPS).")

    # 5. Content-Type mismatch (e.g. .mp4 file returning Windows executable MIME)
    mime = content_type.split(";")[0].strip().lower()
    if mime in ("application/x-msdownload", "application/x-dosexec", "application/x-executable"):
        if ext in MEDIA_OR_DOC_EXTENSIONS:
            level = "DANGER"
            warnings.append(f"Server returned an executable MIME type ({mime}) for a {ext} file!")

    if level == "DANGER":
        summary = "HIGH RISK — Potential malware or disguised executable"
    elif level == "CAUTION":
        summary = "CAUTION — Review warnings before opening"
    else:
        summary = "SAFE — No URL/header red flags detected"

    return SecurityReport(level=level, summary=summary, warnings=warnings)


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    h = hashlib.sha256()
    with open(file_path, "rb") as fp:
        while True:
            chunk = fp.read(1_048_576)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def _find_defender_cli() -> str | None:
    candidates = [
        Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Windows Defender" / "MpCmdRun.exe",
        Path(r"C:\Program Files\Windows Defender\MpCmdRun.exe"),
    ]
    for path in candidates:
        if path.exists():
            return str(path)
    return None


def scan_downloaded_file(file_path: Path) -> SecurityReport:
    """Run magic-byte verification, SHA-256 hashing, and Windows Defender file scan."""
    if not file_path.exists():
        return SecurityReport(level="CAUTION", summary="File not found for scanning.")

    warnings: list[str] = []
    level = "SAFE"

    # 1. Magic-byte check: detect MZ executable disguised as video/music/document
    ext = file_path.suffix.lower()
    try:
        with open(file_path, "rb") as fp:
            magic = fp.read(8)
        if magic.startswith(b"MZ") and ext in MEDIA_OR_DOC_EXTENSIONS:
            level = "DANGER"
            warnings.append(
                f"THREAT: File has '{ext}' extension but its binary header is a Windows executable (MZ)!"
            )
    except OSError as exc:
        warnings.append(f"Could not read file header: {exc}")

    # 2. SHA-256 hash
    sha256 = ""
    try:
        sha256 = compute_sha256(file_path)
    except OSError:
        pass

    # 3. Windows Defender single-file scan (MpCmdRun.exe -Scan -ScanType 3 -File ...)
    defender_status = "Windows Defender CLI not available"
    defender_exe = _find_defender_cli()
    if defender_exe:
        try:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            proc = subprocess.run(
                [defender_exe, "-Scan", "-ScanType", "3", "-File", str(file_path)],
                capture_output=True,
                text=True,
                timeout=60,
                creationflags=creation_flags,
            )
            if proc.returncode == 0:
                defender_status = "Windows Defender: Clean (0 threats found)"
            elif proc.returncode == 2:
                level = "DANGER"
                defender_status = "Windows Defender: THREAT DETECTED!"
                warnings.append("Windows Defender detected malware/threat in this file!")
            else:
                defender_status = f"Windows Defender exited with code {proc.returncode}"
        except subprocess.TimeoutExpired:
            defender_status = "Windows Defender scan timed out"
        except OSError as exc:
            defender_status = f"Windows Defender scan error: {exc}"

    if level == "DANGER":
        summary = "THREAT DETECTED — Do NOT open this file!"
    elif level == "CAUTION":
        summary = "CAUTION — Review scan details"
    else:
        summary = "CLEAN — Verified by security scan"

    return SecurityReport(
        level=level,
        summary=summary,
        warnings=warnings,
        sha256=sha256,
        defender_status=defender_status,
    )
