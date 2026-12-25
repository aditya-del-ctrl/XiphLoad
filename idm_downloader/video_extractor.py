"""Video site extraction and download support via yt-dlp."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from .models import sanitize_filename

VIDEO_SITE_DOMAINS = (
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "dailymotion.com",
    "tiktok.com",
    "instagram.com",
    "facebook.com",
    "fb.watch",
    "twitter.com",
    "x.com",
    "twitch.tv",
    "reddit.com",
)


class VideoDownloadInterrupted(Exception):
    """Raised inside yt-dlp progress hook when user pauses or cancels."""


def is_video_page_url(url: str) -> bool:
    """Return True if URL belongs to a known video-streaming platform."""
    host = (urlparse(url).hostname or "").lower()
    return any(host == dom or host.endswith(f".{dom}") for dom in VIDEO_SITE_DOMAINS)


def _require_yt_dlp():
    try:
        import yt_dlp  # type: ignore
        return yt_dlp
    except ImportError as exc:
        raise RuntimeError(
            "yt-dlp is required for YouTube/video links. "
            "Run: pip install yt-dlp"
        ) from exc


def _is_executable_working(exe_path: str) -> bool:
    try:
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(
            [exe_path, "-version"],
            capture_output=True,
            timeout=5,
            creationflags=flags,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _find_ffmpeg() -> str | None:
    """Locate a working ffmpeg binary on PATH, WinGet install dirs, or imageio-ffmpeg."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg and _is_executable_working(system_ffmpeg):
        return system_ffmpeg

    local_app_data = Path(os.environ.get("LOCALAPPDATA", ""))
    candidates: list[Path] = []
    if local_app_data:
        candidates.append(local_app_data / "Microsoft" / "WinGet" / "Links" / "ffmpeg.exe")
        pkg_root = local_app_data / "Microsoft" / "WinGet" / "Packages"
        if pkg_root.exists():
            candidates.extend(pkg_root.glob("Gyan.FFmpeg*/*/bin/ffmpeg.exe"))
    candidates.append(Path(r"C:\ffmpeg\bin\ffmpeg.exe"))

    for cand in candidates:
        if cand.exists() and _is_executable_working(str(cand)):
            return str(cand)

    try:
        import imageio_ffmpeg  # type: ignore
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).exists() and _is_executable_working(exe):
            return exe
    except Exception:
        pass
    return None


def _select_format(has_ffmpeg: bool, quality_format: str = "max") -> str:
    if quality_format == "audio":
        return "bestaudio/best"
    if quality_format.startswith("height:"):
        h = quality_format.split(":", 1)[1]
        if has_ffmpeg:
            return f"bestvideo[height<={h}]+bestaudio/best[height<={h}]/best"
        return f"b[height<={h}][ext=mp4]/b[height<={h}]/best[height<={h}]/best"
    if has_ffmpeg:
        # True max quality: highest resolution (4K/2K/1080p) + best audio
        return "bestvideo+bestaudio/best"
    # Single-file format with both video & audio (capped by YouTube when ffmpeg unavailable)
    return "b[ext=mp4]/b/best[vcodec!=none][acodec!=none]/best"


def _fallback_opts(opts: dict, has_ffmpeg: bool) -> dict:
    """Build fallback yt-dlp options when the primary format selector fails."""
    fallback = dict(opts)
    fallback["extractor_args"] = {
        "youtube": {"player_client": ["web", "tv", "ios", "android"]}
    }
    if has_ffmpeg:
        fallback["format"] = "bv*+ba/b"
    else:
        fallback["format"] = "b/best[acodec!=none]/best"
    return fallback


def _extract_with_fallback(
    yt_dlp, url: str, opts: dict, download: bool, has_ffmpeg: bool
) -> dict:
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=download)
            return info or {}
    except Exception as exc:
        msg = str(exc)
        if "Requested format is not available" in msg or "ffmpeg is not installed" in msg:
            fb_opts = _fallback_opts(opts, has_ffmpeg)
            with yt_dlp.YoutubeDL(fb_opts) as ydl:
                info = ydl.extract_info(url, download=download)
                return info or {}
        raise


@dataclass
class VideoProbeInfo:
    filename: str
    total_size: int
    quality_label: str
    has_ffmpeg: bool
    available_qualities: list[tuple[str, str]]


def _build_quality_options(info: dict, has_ffmpeg: bool) -> list[tuple[str, str]]:
    options: list[tuple[str, str]] = [("Max Available Quality", "max")]
    heights: set[int] = set()
    for fmt in info.get("formats") or []:
        h = fmt.get("height")
        vcodec = fmt.get("vcodec")
        if h and vcodec and vcodec != "none":
            if not has_ffmpeg and (not fmt.get("acodec") or fmt.get("acodec") == "none"):
                continue
            heights.add(int(h))

    for h in sorted(heights, reverse=True):
        if h >= 2160:
            label = f"{h}p (4K Ultra HD)"
        elif h >= 1440:
            label = f"{h}p (2K QHD)"
        elif h >= 1080:
            label = f"{h}p (Full HD)"
        elif h >= 720:
            label = f"{h}p (HD)"
        else:
            label = f"{h}p"
        options.append((label, f"height:{h}"))

    options.append(("Audio Only (Best Audio)", "audio"))
    return options


def probe_video_url(url: str) -> VideoProbeInfo:
    """Extract video title, extension, approximate size, and max quality via yt-dlp."""
    yt_dlp = _require_yt_dlp()
    ffmpeg_path = _find_ffmpeg()
    has_ffmpeg = ffmpeg_path is not None
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "format": _select_format(has_ffmpeg),
        "format_sort": ["res", "fps", "vbr"],
    }
    if ffmpeg_path:
        opts["ffmpeg_location"] = ffmpeg_path
    info = _extract_with_fallback(yt_dlp, url, opts, download=False, has_ffmpeg=has_ffmpeg)
    if not info:
        raise RuntimeError("Could not extract video information.")
    if "entries" in info and info["entries"]:
        info = info["entries"][0]
    title = sanitize_filename(str(info.get("title") or "video"))
    ext = str(info.get("ext") or "mp4").lstrip(".")
    if has_ffmpeg:
        ext = "mp4"

    # Estimate combined size for merged streams (requested_formats)
    size = int(info.get("filesize") or info.get("filesize_approx") or -1)
    if size <= 0 and isinstance(info.get("requested_formats"), list):
        total = sum(int(f.get("filesize") or f.get("filesize_approx") or 0) for f in info["requested_formats"])
        if total > 0:
            size = total

    height = int(info.get("height") or 0)
    fps = int(info.get("fps") or 0)
    if height >= 2160:
        res_tag = f"{height}p (4K)"
    elif height >= 1440:
        res_tag = f"{height}p (2K)"
    elif height > 0:
        res_tag = f"{height}p"
    else:
        res_tag = "Best"
    if fps > 30:
        res_tag = f"{res_tag} {fps}fps"
    if not has_ffmpeg:
        res_tag += " [FFmpeg missing/blocked - install FFmpeg for 1080p/4K]"

    return VideoProbeInfo(
        filename=f"{title}.{ext}",
        total_size=size,
        quality_label=res_tag,
        has_ffmpeg=has_ffmpeg,
        available_qualities=_build_quality_options(info, has_ffmpeg),
    )


def download_video_url(
    url: str,
    save_dir: str,
    filename: str,
    on_progress: Callable[[int, int, float, float | None], None],
    should_stop: Callable[[], bool],
    quality_format: str = "max",
) -> Path:
    """Download a video page URL using yt-dlp and return the final file path."""
    yt_dlp = _require_yt_dlp()
    ffmpeg_path = _find_ffmpeg()
    has_ffmpeg = ffmpeg_path is not None

    stem = Path(filename).stem
    out_template = str(Path(save_dir) / f"{stem}.%(ext)s")
    final_path_holder: list[Path] = []

    def _hook(d: dict) -> None:
        if should_stop():
            raise VideoDownloadInterrupted("Paused or cancelled by user.")
        status = d.get("status")
        if status == "downloading":
            downloaded = int(d.get("downloaded_bytes") or 0)
            total = int(d.get("total_bytes") or d.get("total_bytes_estimate") or -1)
            speed = float(d.get("speed") or 0.0)
            eta = d.get("eta")
            on_progress(downloaded, total, speed, float(eta) if eta is not None else None)
        elif status == "finished":
            fname = d.get("filename")
            if fname:
                final_path_holder.append(Path(fname))

    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "format": _select_format(has_ffmpeg, quality_format),
        "format_sort": ["res", "fps", "vbr"],
        "outtmpl": out_template,
        "continuedl": True,
        "concurrent_fragment_downloads": 16,
        "http_chunk_size": 10_485_760,
        "buffersize": 2_097_152,
        "retries": 10,
        "fragment_retries": 10,
        "progress_hooks": [_hook],
    }
    if ffmpeg_path and quality_format != "audio":
        opts["ffmpeg_location"] = ffmpeg_path
        opts["merge_output_format"] = "mp4"

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=True)
            if info:
                prepared = Path(ydl.prepare_filename(info))
                if has_ffmpeg and prepared.with_suffix(".mp4").exists():
                    return prepared.with_suffix(".mp4")
                if prepared.exists():
                    return prepared
    except Exception as exc:
        msg = str(exc)
        if "Requested format is not available" in msg or "ffmpeg is not installed" in msg:
            fb_opts = _fallback_opts(opts, has_ffmpeg)
            with yt_dlp.YoutubeDL(fb_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if info:
                    prepared = Path(ydl.prepare_filename(info))
                    if has_ffmpeg and prepared.with_suffix(".mp4").exists():
                        return prepared.with_suffix(".mp4")
                    if prepared.exists():
                        return prepared
        else:
            raise

    if final_path_holder and final_path_holder[-1].exists():
        return final_path_holder[-1]
    return Path(save_dir) / filename
