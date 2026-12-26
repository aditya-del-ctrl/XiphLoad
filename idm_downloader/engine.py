"""Multi-connection segmented download engine powered by asyncio and httpx."""

from __future__ import annotations

import asyncio
import os
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import httpx

from .models import (
    AppSettings,
    DownloadCategory,
    DownloadStatus,
    DownloadTask,
    SegmentInfo,
    create_segments,
    detect_category,
    ensure_filename_extension,
    extract_filename_from_cd,
    extract_filename_from_url,
    sanitize_filename,
)
from .storage import StorageManager
from .video_extractor import (
    VideoDownloadInterrupted,
    download_video_url,
    is_video_page_url,
    probe_video_url,
)

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept": "*/*",
    "Accept-Encoding": "identity",
}
CHUNK_SIZE = 1_048_576  # 1 MB stream read size
WRITE_BUFFER_SIZE = 2_097_152  # 2 MB per-segment write buffer
MAX_RETRIES = 3


@dataclass
class ProbeResult:
    """Metadata discovered from probing a download URL."""

    final_url: str
    filename: str
    total_size: int  # -1 if unknown
    supports_range: bool
    etag: str = ""
    last_modified: str = ""
    content_type: str = ""
    quality_label: str = ""
    available_qualities: list[tuple[str, str]] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.available_qualities is None:
            self.available_qualities = []


def _write_at(fp, pos: int, data: bytes) -> None:
    fp.seek(pos)
    fp.write(data)


def resolve_unique_filename(save_dir: Path, filename: str, reserved: set[Path] | None = None) -> str:
    """Keep every transfer's destination and partial file separate."""
    path = Path(filename)
    index = 0
    while True:
        name = filename if not index else f"{path.stem} ({index}){path.suffix}"
        target = save_dir / name
        if (not reserved or target not in reserved) and not target.exists() and not (save_dir / f"{name}.idm.part").exists():
            return name
        index += 1


async def _resolve_pinterest_media(client: httpx.AsyncClient, url: str) -> str:
    """Extract direct high-res image or video URL from a Pinterest pin page."""
    try:
        resp = await client.get(url, headers=DEFAULT_HEADERS, follow_redirects=True)
        if resp.status_code >= 400:
            return url
        final = str(resp.url)
        # Already a direct pinimg media URL
        if "i.pinimg.com" in final or "v1.pinimg.com" in final:
            return final
        html = resp.text
        # Prefer original pinimg media, then og:video / og:image
        for pattern in (
            r'https://v1\.pinimg\.com/videos/[^\s"\'<>]+\.mp4',
            r'https://i\.pinimg\.com/originals/[^\s"\'<>]+\.(?:png|jpg|jpeg|gif|webp)',
            r'<meta[^>]+property=["\']og:video["\'][^>]+content=["\']([^"\']+)["\']',
            r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
            r'https://i\.pinimg\.com/\d+x/[^\s"\'<>]+\.(?:png|jpg|jpeg|gif|webp)',
        ):
            match = re.search(pattern, html, re.IGNORECASE)
            if match:
                return match.group(1) if match.lastindex else match.group(0)
    except httpx.HTTPError:
        pass
    return url


async def probe_url_async(client: httpx.AsyncClient, url: str) -> ProbeResult:
    """Probe URL via HEAD (with Range GET fallback), Pinterest media, or yt-dlp."""
    host = (url.split("//", 1)[-1].split("/", 1)[0]).lower()
    if "pinterest." in host or host == "pin.it":
        url = await _resolve_pinterest_media(client, url)

    if is_video_page_url(url):
        vinfo = await asyncio.to_thread(probe_video_url, url)
        return ProbeResult(
            final_url=url,
            filename=vinfo.filename,
            total_size=vinfo.total_size,
            supports_range=True,
            content_type="video/mp4",
            quality_label=vinfo.quality_label,
            available_qualities=vinfo.available_qualities,
        )

    total_size = -1
    supports_range = False
    filename: str | None = None
    final_url = url
    etag = ""
    last_modified = ""
    content_type = ""

    try:
        resp = await client.head(url, headers=DEFAULT_HEADERS, follow_redirects=True)
        if resp.status_code < 400:
            final_url = str(resp.url)
            etag = resp.headers.get("etag", "")
            last_modified = resp.headers.get("last-modified", "")
            content_type = resp.headers.get("content-type", "")
            filename = extract_filename_from_cd(resp.headers.get("content-disposition"))
            accept_ranges = resp.headers.get("accept-ranges", "").lower()
            supports_range = "bytes" in accept_ranges
            cl = resp.headers.get("content-length")
            if cl and cl.isdigit():
                total_size = int(cl)
    except httpx.HTTPError:
        pass

    # Fallback to Range GET 0-0 if HEAD failed or didn't reveal size/range support
    if total_size <= 0 or not supports_range:
        try:
            headers = {**DEFAULT_HEADERS, "Range": "bytes=0-0"}
            async with client.stream("GET", url, headers=headers, follow_redirects=True) as resp:
                if resp.status_code in (200, 206):
                    final_url = str(resp.url)
                    etag = etag or resp.headers.get("etag", "")
                    last_modified = last_modified or resp.headers.get("last-modified", "")
                    content_type = content_type or resp.headers.get("content-type", "")
                    if not filename:
                        filename = extract_filename_from_cd(resp.headers.get("content-disposition"))

                    if resp.status_code == 206:
                        supports_range = True
                        cr = resp.headers.get("content-range", "")
                        match = re.search(r"bytes\s+\d+-\d+/(\d+)", cr)
                        if match:
                            total_size = int(match.group(1))
                    else:
                        cl = resp.headers.get("content-length")
                        if cl and cl.isdigit() and total_size <= 0:
                            total_size = int(cl)
                        if "bytes" in resp.headers.get("accept-ranges", "").lower():
                            supports_range = True
        except httpx.HTTPError:
            pass

    if not filename:
        filename = extract_filename_from_url(final_url)

    filename = ensure_filename_extension(sanitize_filename(filename), content_type, final_url)

    return ProbeResult(
        final_url=final_url,
        filename=filename,
        total_size=total_size,
        supports_range=supports_range,
        etag=etag,
        last_modified=last_modified,
        content_type=content_type,
    )


class DownloadEngine:
    """Manages download lifecycle, concurrency, pause/resume, and segmented transfers."""

    def __init__(
        self,
        storage: StorageManager | None = None,
        on_task_updated: Callable[[DownloadTask], None] | None = None,
        on_task_completed: Callable[[DownloadTask], None] | None = None,
        on_task_error: Callable[[DownloadTask, str], None] | None = None,
    ) -> None:
        self.storage = storage or StorageManager()
        self.settings: AppSettings = self.storage.load_settings()
        self.tasks: dict[str, DownloadTask] = {}
        for task in self.storage.load_tasks():
            self.tasks[task.id] = task

        self.on_task_updated = on_task_updated
        self.on_task_completed = on_task_completed
        self.on_task_error = on_task_error

        self._closing = False
        self._slot_lock = threading.Lock()
        self._reserved: set[str] = set()
        self._active_asyncio_tasks: dict[str, asyncio.Task[None]] = {}
        self._pause_flags: dict[str, bool] = {}
        self._cancel_flags: dict[str, bool] = {}

        self._loop = asyncio.new_event_loop()
        self._client = httpx.AsyncClient(
            follow_redirects=True,
            timeout=httpx.Timeout(20.0, read=60.0, pool=10.0),
            limits=httpx.Limits(max_connections=64, max_keepalive_connections=16),
        )
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run_loop, name="IDM-Engine", daemon=True)
        self._thread.start()
        self._ready.wait()

    def _run_loop(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.call_soon(self._ready.set)
        try:
            self._loop.run_forever()
        finally:
            self._loop.close()

    def shutdown(self) -> None:
        """Gracefully pause active downloads, persist state, and stop the event loop."""
        with self._slot_lock:
            if self._closing:
                return
            self._closing = True
            running = list(self._reserved)
        for task_id in running:
            self.pause_download(task_id)
        self.storage.save_tasks(list(self.tasks.values()))

        async def _close() -> None:
            if self._active_asyncio_tasks:
                await asyncio.gather(*self._active_asyncio_tasks.values(), return_exceptions=True)
            await self._client.aclose()
            self._loop.call_soon(self._loop.stop)

        if self._loop.is_running():
            asyncio.run_coroutine_threadsafe(_close(), self._loop)
            self._thread.join(timeout=3.0)

    def submit_probe(self, url: str, timeout: float = 15.0):
        """Return a cancellable future for GUI and synchronous callers."""
        if self._closing:
            raise RuntimeError("Download engine is shutting down.")
        return asyncio.run_coroutine_threadsafe(
            asyncio.wait_for(probe_url_async(self._client, url), timeout), self._loop
        )

    def probe_url(self, url: str, timeout: float = 15.0) -> ProbeResult:
        future = self.submit_probe(url, timeout)
        try:
            return future.result(timeout=timeout)
        except TimeoutError:
            future.cancel()
            raise

    def update_settings(self, new_settings: AppSettings) -> None:
        self.settings = new_settings
        self.storage.save_settings(new_settings)
        if self._reserved:
            self.start_queue()

    def _unique_name(self, directory: Path, name: str, exclude: str = "") -> str:
        reserved = {t.target_path for t in list(self.tasks.values())
                    if t.id != exclude and t.status != DownloadStatus.COMPLETED}
        return resolve_unique_filename(directory, name, reserved)

    def add_download(
        self,
        url: str,
        filename: str | None = None,
        save_dir: str | None = None,
        category: DownloadCategory | None = None,
        num_connections: int | None = None,
        total_size: int = -1,
        supports_range: bool = False,
        etag: str = "",
        last_modified: str = "",
        quality_format: str = "max",
        start_immediately: bool = True,
    ) -> DownloadTask:
        """Create a new DownloadTask, persist it, and optionally start it."""
        target_dir = Path(save_dir or self.settings.default_save_dir)
        target_dir.mkdir(parents=True, exist_ok=True)

        raw_name = sanitize_filename(filename or extract_filename_from_url(url))
        with self._slot_lock:
            unique_name = self._unique_name(target_dir, raw_name)
            resolved_cat = category or (
                detect_category(unique_name) if self.settings.auto_categorize else DownloadCategory.OTHER
            )
            conns = max(1, min(32, num_connections or self.settings.max_connections))

            task = DownloadTask(
                url=url,
                filename=unique_name,
                save_dir=str(target_dir),
                category=resolved_cat,
                total_size=total_size,
                supports_range=supports_range,
                num_connections=conns,
                status=DownloadStatus.QUEUED,
                etag=etag,
                last_modified=last_modified,
                quality_format=quality_format,
            )
            self.tasks[task.id] = task
        self.storage.save_tasks(list(self.tasks.values()))
        self._emit_updated(task)

        if start_immediately:
            self.start_download(task.id)
        return task

    def start_download(self, task_id: str, *, queued_only: bool = False) -> None:
        """Start or resume a download task if concurrency allows, else queue it."""
        task = self.tasks.get(task_id)
        if not task or task.status == DownloadStatus.COMPLETED:
            return
        # Reserve before submission so rapid UI calls cannot oversubscribe the loop.
        with self._slot_lock:
            if self._closing or task_id in self._reserved or self.tasks.get(task_id) is not task:
                return
            if queued_only and task.status != DownloadStatus.QUEUED:
                return
            queued = len(self._reserved) >= self.settings.max_concurrent_downloads
            if queued:
                task.status = DownloadStatus.QUEUED
            else:
                self._reserved.add(task_id)
                self._pause_flags[task_id] = False
                self._cancel_flags[task_id] = False
                task.status = DownloadStatus.CONNECTING
        if queued:
            self._emit_updated(task)
            self.storage.save_tasks(list(self.tasks.values()))
            return

        task.error_message = ""
        self._emit_updated(task)

        async def _launch() -> None:
            atask = asyncio.create_task(self._execute_download(task))
            self._active_asyncio_tasks[task_id] = atask
            try:
                await atask
            finally:
                self._active_asyncio_tasks.pop(task_id, None)
                self._pause_flags.pop(task_id, None)
                self._cancel_flags.pop(task_id, None)
                with self._slot_lock:
                    self._reserved.discard(task_id)
                self.start_queue()

        asyncio.run_coroutine_threadsafe(_launch(), self._loop)

    def pause_download(self, task_id: str) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return
        if task.status in (DownloadStatus.DOWNLOADING, DownloadStatus.CONNECTING, DownloadStatus.QUEUED):
            self._pause_flags[task_id] = True
            if task.status == DownloadStatus.QUEUED:
                task.status = DownloadStatus.PAUSED
                task.speed_bps = 0.0
                task.eta_seconds = None
                self.storage.save_tasks(list(self.tasks.values()))
                self._emit_updated(task)

    def pause_all(self) -> None:
        # Pause waiting entries first, before any active slot becomes available.
        tasks = sorted(list(self.tasks.values()), key=lambda t: t.status != DownloadStatus.QUEUED)
        for task in tasks:
            self.pause_download(task.id)

    def cancel_download(self, task_id: str, delete_files: bool = False) -> None:
        task = self.tasks.get(task_id)
        if not task:
            return
        self._cancel_flags[task_id] = True
        self._pause_flags[task_id] = True
        if task.status == DownloadStatus.QUEUED:
            task.status = DownloadStatus.CANCELLED
        # Always clean up partial/temp files for cancelled tasks
        self._delete_task_temp_files(task)
        if delete_files:
            if task.target_path.exists():
                try:
                    task.target_path.unlink()
                except OSError:
                    pass
            self.tasks.pop(task_id, None)
        self.storage.save_tasks(list(self.tasks.values()))
        if not delete_files:
            self._emit_updated(task)

    @staticmethod
    def _delete_task_temp_files(task: DownloadTask) -> tuple[int, int]:
        count = 0
        freed = 0
        save_dir = Path(task.save_dir)
        candidates: list[Path] = [task.part_path]
        if save_dir.exists():
            stem = Path(task.filename).stem
            for pattern in (f"{stem}.*.part", f"{stem}.part*", f"{stem}.*.ytdl", f"{stem}.ytdl", f"{stem}.temp.*"):
                candidates.extend(save_dir.glob(pattern))
        for p in set(candidates):
            if p.exists() and p.is_file():
                try:
                    sz = p.stat().st_size
                    p.unlink()
                    count += 1
                    freed += sz
                except OSError:
                    pass
        return count, freed

    def cleanup_temp_files(self, include_paused: bool = True) -> tuple[int, int]:
        """Remove leftover .part / .idm.part / .ytdl temp files and cancelled tasks."""
        protected_statuses = {
            DownloadStatus.DOWNLOADING,
            DownloadStatus.CONNECTING,
            DownloadStatus.QUEUED,
        }
        if not include_paused:
            protected_statuses.add(DownloadStatus.PAUSED)

        protected_stems: set[str] = set()
        scan_dirs: set[Path] = {Path(self.settings.default_save_dir)}
        to_remove: list[str] = []

        for tid, task in self.tasks.items():
            scan_dirs.add(Path(task.save_dir))
            if task.status in protected_statuses:
                protected_stems.add(Path(task.filename).stem)
            elif task.status == DownloadStatus.CANCELLED or (
                include_paused and task.status in (DownloadStatus.PAUSED, DownloadStatus.ERROR)
            ):
                to_remove.append(tid)

        files_deleted = 0
        bytes_freed = 0

        for tid in to_remove:
            task = self.tasks.get(tid)
            if task:
                c, f = self._delete_task_temp_files(task)
                files_deleted += c
                bytes_freed += f
                self.tasks.pop(tid, None)
                self._pause_flags.pop(tid, None)
                self._cancel_flags.pop(tid, None)

        # Also sweep any orphaned temp files left in download directories
        temp_globs = ("*.idm.part", "*.part", "*.part-Frag*", "*.ytdl", "*.temp.mp4", "*.temp.webm", "*.temp.mkv")
        for d in scan_dirs:
            if not d.exists():
                continue
            for pat in temp_globs:
                for p in d.glob(pat):
                    if not p.is_file():
                        continue
                    if any(p.name.startswith(stem) for stem in protected_stems if stem):
                        continue
                    try:
                        sz = p.stat().st_size
                        p.unlink()
                        files_deleted += 1
                        bytes_freed += sz
                    except OSError:
                        pass

        self.storage.save_tasks(list(self.tasks.values()))
        return files_deleted, bytes_freed

    def remove_task(self, task_id: str, delete_file: bool = False) -> None:
        self.cancel_download(task_id, delete_files=delete_file)
        with self._slot_lock:
            self.tasks.pop(task_id, None)
            # A running worker still needs to observe the cancellation.
            if task_id not in self._reserved:
                self._pause_flags.pop(task_id, None)
                self._cancel_flags.pop(task_id, None)
        self.storage.save_tasks(list(self.tasks.values()))

    def clear_completed(self) -> None:
        to_remove = [
            tid for tid, t in self.tasks.items() if t.status == DownloadStatus.COMPLETED
        ]
        for tid in to_remove:
            self.tasks.pop(tid, None)
        self.storage.save_tasks(list(self.tasks.values()))

    def start_queue(self) -> None:
        """Fill free slots in insertion order. A finishing worker calls this again."""
        with self._slot_lock:
            if self._closing:
                return
            waiting = [t.id for t in list(self.tasks.values())
                       if t.status == DownloadStatus.QUEUED and t.id not in self._reserved]
        for task_id in waiting:
            with self._slot_lock:
                if len(self._reserved) >= self.settings.max_concurrent_downloads:
                    break
            self.start_download(task_id, queued_only=True)

    async def _execute_download(self, task: DownloadTask) -> None:
        assert self._client is not None
        if is_video_page_url(task.url):
            await self._execute_video_download(task)
            return

        try:
            # Probe if metadata is missing or segments haven't been created yet
            if not task.segments:
                probe = await probe_url_async(self._client, task.url)
                task.url = probe.final_url
                if not Path(task.filename).suffix and Path(probe.filename).suffix:
                    new_name = ensure_filename_extension(
                        task.filename, probe.content_type, probe.final_url
                    )
                    if new_name == task.filename and Path(probe.filename).suffix:
                        new_name = f"{task.filename}{Path(probe.filename).suffix}"
                    with self._slot_lock:
                        task.filename = self._unique_name(Path(task.save_dir), new_name, task.id)
                    if self.settings.auto_categorize:
                        task.category = detect_category(task.filename)
                if probe.total_size > 0:
                    task.total_size = probe.total_size
                task.supports_range = probe.supports_range
                task.etag = probe.etag
                task.last_modified = probe.last_modified
                task.segments = create_segments(
                    total_size=task.total_size,
                    num_connections=task.num_connections,
                    supports_range=task.supports_range,
                )

            Path(task.save_dir).mkdir(parents=True, exist_ok=True)
            part_path = task.part_path
            is_new_file = not part_path.exists()
            # Saved offsets are valid only if the corresponding bytes still exist.
            required = max((seg.current_offset for seg in task.segments if seg.downloaded_bytes), default=0)
            if is_new_file or part_path.stat().st_size < required or not task.supports_range:
                task.segments = create_segments(task.total_size, task.num_connections, task.supports_range)
                is_new_file = True
            mode = "wb" if is_new_file else "r+b"
            file_lock = asyncio.Lock()

            task.status = DownloadStatus.DOWNLOADING
            self._emit_updated(task)

            # Shared byte counter for speed / ETA calculation
            last_tick_time = time.monotonic()
            last_tick_bytes = task.recalculate_downloaded()
            ema_speed = 0.0
            stop_monitor = asyncio.Event()

            async def _progress_monitor() -> None:
                nonlocal last_tick_time, last_tick_bytes, ema_speed
                while not stop_monitor.is_set():
                    await asyncio.sleep(0.15)
                    now = time.monotonic()
                    dt = max(0.001, now - last_tick_time)
                    current_bytes = task.recalculate_downloaded()
                    delta = max(0, current_bytes - last_tick_bytes)
                    instant_speed = delta / dt
                    ema_speed = instant_speed if ema_speed == 0 else (0.35 * instant_speed + 0.65 * ema_speed)
                    task.speed_bps = ema_speed
                    if task.total_size > 0 and ema_speed > 0:
                        remaining = max(0, task.total_size - current_bytes)
                        task.eta_seconds = remaining / ema_speed
                    else:
                        task.eta_seconds = None
                    last_tick_time = now
                    last_tick_bytes = current_bytes
                    self._emit_updated(task)

            monitor_task = asyncio.create_task(_progress_monitor())
            fallback_to_single = asyncio.Event()

            with open(part_path, mode, buffering=0) as fp:
                if is_new_file and task.total_size > 0:
                    try:
                        fp.truncate(task.total_size)
                    except OSError:
                        pass
                try:
                    pending_segments = [s for s in task.segments if not s.is_finished]
                    if pending_segments:
                        coros = [
                            self._download_segment(
                                task, seg, fp, file_lock, fallback_to_single
                            )
                            for seg in pending_segments
                        ]
                        # Drain every writer before restarting or closing the shared file.
                        results = await asyncio.gather(*coros, return_exceptions=True)
                        if fallback_to_single.is_set():
                            task.supports_range = False
                            task.segments = create_segments(task.total_size, 1, False)
                            fallback_to_single.clear()
                            await self._download_segment(
                                task, task.segments[0], fp, file_lock, fallback_to_single
                            )
                        else:
                            for result in results:
                                if isinstance(result, BaseException):
                                    raise result
                finally:
                    stop_monitor.set()
                    await monitor_task

            task.recalculate_downloaded()
            task.speed_bps = 0.0
            task.eta_seconds = None

            if self._cancel_flags.get(task.id):
                task.status = DownloadStatus.CANCELLED
                if part_path.exists():
                    try:
                        part_path.unlink()
                    except OSError:
                        pass
                self.storage.save_tasks(list(self.tasks.values()))
                self._emit_updated(task)
                return

            if self._pause_flags.get(task.id):
                task.status = DownloadStatus.PAUSED
                for seg in task.segments:
                    if seg.status == "Downloading":
                        seg.status = "Paused"
                    seg.speed_bps = 0.0
                self.storage.save_tasks(list(self.tasks.values()))
                self._emit_updated(task)
                return

            # Verify all segments completed
            if all(s.is_finished for s in task.segments):
                if task.total_size <= 0:
                    task.total_size = task.downloaded_size
                target = task.target_path
                if target.exists():
                    target = Path(task.save_dir) / resolve_unique_filename(
                        Path(task.save_dir), task.filename
                    )
                    task.filename = target.name
                os.replace(part_path, target)
                task.status = DownloadStatus.COMPLETED
                task.completed_at = time.time()
                self.storage.save_tasks(list(self.tasks.values()))
                self._emit_updated(task)
                if self.on_task_completed:
                    self.on_task_completed(task)
            else:
                task.status = DownloadStatus.ERROR
                task.error_message = "One or more segments failed to complete."
                self.storage.save_tasks(list(self.tasks.values()))
                self._emit_updated(task)
                if self.on_task_error:
                    self.on_task_error(task, task.error_message)

        except Exception as exc:
            task.status = DownloadStatus.ERROR
            task.speed_bps = 0.0
            task.eta_seconds = None
            task.error_message = str(exc)
            self.storage.save_tasks(list(self.tasks.values()))
            self._emit_updated(task)
            if self.on_task_error:
                self.on_task_error(task, task.error_message)

    async def _download_segment(
        self,
        task: DownloadTask,
        seg: SegmentInfo,
        fp,
        file_lock: asyncio.Lock,
        fallback_to_single: asyncio.Event,
    ) -> None:
        assert self._client is not None
        seg.status = "Downloading"

        for attempt in range(MAX_RETRIES + 1):
            if self._pause_flags.get(task.id) or self._cancel_flags.get(task.id):
                seg.status = "Paused"
                seg.speed_bps = 0.0
                return

            if fallback_to_single.is_set():
                return

            headers = dict(DEFAULT_HEADERS)
            if task.supports_range and seg.end_byte >= 0:
                headers["Range"] = f"bytes={seg.current_offset}-{seg.end_byte}"

                validator = task.etag if task.etag and not task.etag.startswith("W/") else task.last_modified
                if validator:
                    headers["If-Range"] = validator
            else:
                # Full responses always start at byte zero, including retries.
                fp.truncate(0)
                seg.downloaded_bytes = 0

            try:
                async with self._client.stream("GET", task.url, headers=headers) as resp:
                    if resp.status_code >= 400:
                        raise httpx.HTTPStatusError(
                            f"HTTP {resp.status_code}",
                            request=resp.request,
                            response=resp,
                        )

                    if resp.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ValueError("Server returned encoded data despite requesting identity encoding")
                    if resp.status_code == 200 and "Range" in headers:
                        fallback_to_single.set()
                        return
                    if resp.status_code == 206:
                        expected = f"bytes {seg.current_offset}-{seg.end_byte}/{task.total_size}"
                        if "Range" not in headers or resp.headers.get("content-range", "").lower() != expected:
                            raise ValueError(f"Invalid Content-Range, expected {expected}")
                    elif resp.status_code != 200:
                        raise ValueError(f"Unexpected HTTP status {resp.status_code}")
                    elif resp.headers.get("content-length", "").isdigit():
                        task.total_size = int(resp.headers["content-length"])
                        seg.end_byte = task.total_size - 1

                    seg_last_time = time.monotonic()
                    seg_last_bytes = 0
                    buf = bytearray()
                    buf_start_offset = seg.current_offset

                    async def _flush_buffer() -> None:
                        nonlocal buf_start_offset
                        if not buf:
                            return
                        data = bytes(buf)
                        pos = buf_start_offset
                        async with file_lock:
                            await asyncio.to_thread(_write_at, fp, pos, data)
                        seg.downloaded_bytes += len(data)
                        buf.clear()
                        buf_start_offset = seg.current_offset

                    use_raw = not resp.headers.get("content-encoding")
                    stream_iter = resp.aiter_raw() if use_raw else resp.aiter_bytes(CHUNK_SIZE)
                    try:
                        async for chunk in stream_iter:
                            if fallback_to_single.is_set() or self._pause_flags.get(task.id) or self._cancel_flags.get(task.id):
                                await _flush_buffer()
                                seg.status = "Paused"
                                seg.speed_bps = 0.0
                                return

                            if not chunk:
                                continue

                            if seg.end_byte >= 0 and seg.current_offset + len(buf) + len(chunk) > seg.end_byte + 1:
                                raise ValueError("Response exceeds the expected download size")

                            buf.extend(chunk)
                            seg_last_bytes += len(chunk)

                            if len(buf) >= WRITE_BUFFER_SIZE:
                                await _flush_buffer()

                            now = time.monotonic()
                            dt = now - seg_last_time
                            if dt >= 0.2:
                                seg.speed_bps = seg_last_bytes / dt
                                seg_last_time = now
                                seg_last_bytes = 0

                            # Optional global speed limit
                            limit_kbps = self.settings.speed_limit_kbps
                            if limit_kbps > 0:
                                active_segs = max(1, sum(1 for s in task.segments if s.status == "Downloading"))
                                per_seg_bps = (limit_kbps * 1024) / active_segs
                                expected_time = len(chunk) / max(1.0, per_seg_bps)
                                if expected_time > 0.001:
                                    await asyncio.sleep(expected_time)

                    finally:
                        await _flush_buffer()

                if seg.end_byte >= 0 and not seg.is_finished:
                    raise httpx.RemoteProtocolError("Incomplete download response")
                seg.status = "Completed"
                seg.speed_bps = 0.0
                return

            except (httpx.HTTPError, OSError) as exc:
                if self._pause_flags.get(task.id) or self._cancel_flags.get(task.id):
                    seg.status = "Paused"
                    seg.speed_bps = 0.0
                    return
                if attempt < MAX_RETRIES:
                    await asyncio.sleep(2 ** attempt)
                    continue
                seg.status = "Error"
                seg.speed_bps = 0.0
                raise exc

    async def _execute_video_download(self, task: DownloadTask) -> None:
        """Download a video platform URL via yt-dlp in a worker thread."""
        try:
            Path(task.save_dir).mkdir(parents=True, exist_ok=True)
            if not task.segments:
                end_b = task.total_size - 1 if task.total_size > 0 else -1
                task.segments = [SegmentInfo(index=0, start_byte=0, end_byte=end_b)]

            task.status = DownloadStatus.DOWNLOADING
            self._emit_updated(task)
            last_emit = 0.0

            def _on_progress(downloaded: int, total: int, speed: float, eta: float | None) -> None:
                nonlocal last_emit
                if total > 0:
                    task.total_size = total
                    task.segments[0].end_byte = total - 1
                task.downloaded_size = downloaded
                task.segments[0].downloaded_bytes = downloaded
                task.segments[0].status = "Downloading"
                task.segments[0].speed_bps = speed
                task.speed_bps = speed
                task.eta_seconds = eta

                now = time.monotonic()
                if now - last_emit >= 0.15:
                    last_emit = now
                    self._emit_updated(task)

            def _should_stop() -> bool:
                return bool(self._pause_flags.get(task.id) or self._cancel_flags.get(task.id))

            final_path = await asyncio.to_thread(
                download_video_url,
                task.url,
                task.save_dir,
                task.filename,
                _on_progress,
                _should_stop,
                task.quality_format,
            )

            task.filename = final_path.name
            if self.settings.auto_categorize:
                task.category = detect_category(task.filename)
            if final_path.exists():
                actual_size = final_path.stat().st_size
                task.total_size = actual_size
                task.downloaded_size = actual_size
                task.segments[0].end_byte = actual_size - 1
                task.segments[0].downloaded_bytes = actual_size
            task.segments[0].status = "Completed"
            task.segments[0].speed_bps = 0.0
            task.speed_bps = 0.0
            task.eta_seconds = None
            task.status = DownloadStatus.COMPLETED
            task.completed_at = time.time()
            self.storage.save_tasks(list(self.tasks.values()))
            self._emit_updated(task)
            if self.on_task_completed:
                self.on_task_completed(task)

        except VideoDownloadInterrupted:
            task.speed_bps = 0.0
            task.eta_seconds = None
            task.segments[0].speed_bps = 0.0
            if self._cancel_flags.get(task.id):
                task.status = DownloadStatus.CANCELLED
            else:
                task.status = DownloadStatus.PAUSED
                task.segments[0].status = "Paused"
            self.storage.save_tasks(list(self.tasks.values()))
            self._emit_updated(task)

        except Exception as exc:
            task.status = DownloadStatus.ERROR
            task.speed_bps = 0.0
            task.eta_seconds = None
            task.error_message = str(exc)
            self.storage.save_tasks(list(self.tasks.values()))
            self._emit_updated(task)
            if self.on_task_error:
                self.on_task_error(task, task.error_message)

    def _emit_updated(self, task: DownloadTask) -> None:
        if self.on_task_updated:
            self.on_task_updated(task)
