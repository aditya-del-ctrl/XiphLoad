"""Integration tests for DownloadEngine using a local HTTP range server."""

from __future__ import annotations

import hashlib
import threading
import pytest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from idm_downloader.engine import DownloadEngine
from idm_downloader.models import DownloadStatus, create_segments
from idm_downloader.storage import StorageManager


def _sample_text(size: int) -> bytes:
    """Numbered plain-text lines make misplaced ranges detectable."""
    lines = (f"XiphLoad example line {i:08d}\n" for i in range(size // 30 + 1))
    return "".join(lines).encode("ascii")[:size]


def _make_handler(payload: bytes, support_range: bool = True):
    class RangeHandler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):
            pass

        def do_HEAD(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(payload)))
            if support_range:
                self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Disposition", 'attachment; filename="download-example.txt"')
            self.end_headers()

        def do_GET(self):
            range_hdr = self.headers.get("Range")
            if support_range and range_hdr and range_hdr.startswith("bytes="):
                spec = range_hdr.replace("bytes=", "")
                start_s, end_s = spec.split("-", 1)
                start = int(start_s)
                end = int(end_s) if end_s else len(payload) - 1
                end = min(end, len(payload) - 1)
                chunk = payload[start : end + 1]
                self.send_response(206)
                self.send_header("Content-Length", str(len(chunk)))
                self.send_header("Content-Range", f"bytes {start}-{end}/{len(payload)}")
                self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                self.wfile.write(chunk)
            else:
                self.send_response(200)
                self.send_header("Content-Length", str(len(payload)))
                if support_range:
                    self.send_header("Accept-Ranges", "bytes")
                self.end_headers()
                self.wfile.write(payload)

    return RangeHandler


def _start_server(payload: bytes, support_range: bool = True):
    server = ThreadingHTTPServer(("127.0.0.1", 0), _make_handler(payload, support_range))
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, f"http://127.0.0.1:{port}/download-example.txt"


def test_segmented_download_integrity(tmp_path: Path):
    payload = _sample_text(1_200_000)  # ~1.2 MB -> splits across 4 connections
    expected_sha = hashlib.sha256(payload).hexdigest()
    server, url = _start_server(payload, support_range=True)

    storage = StorageManager(base_dir=tmp_path / "state")
    done_event = threading.Event()
    engine = DownloadEngine(
        storage=storage,
        on_task_completed=lambda _t: done_event.set(),
    )

    try:
        probe = engine.probe_url(url)
        assert probe.total_size == len(payload)
        assert probe.supports_range is True
        assert probe.filename == "download-example.txt"

        task = engine.add_download(
            url=url,
            filename=probe.filename,
            save_dir=str(tmp_path / "downloads"),
            num_connections=4,
            total_size=probe.total_size,
            supports_range=probe.supports_range,
            start_immediately=True,
        )
        assert done_event.wait(timeout=15.0)
        assert task.status == DownloadStatus.COMPLETED
        assert len(task.segments) == 4
        downloaded_bytes = task.target_path.read_bytes()
        assert hashlib.sha256(downloaded_bytes).hexdigest() == expected_sha
    finally:
        engine.shutdown()
        server.shutdown()


def test_single_stream_fallback(tmp_path: Path):
    payload = _sample_text(300_000)
    expected_sha = hashlib.sha256(payload).hexdigest()
    server, url = _start_server(payload, support_range=False)

    storage = StorageManager(base_dir=tmp_path / "state")
    done_event = threading.Event()
    engine = DownloadEngine(
        storage=storage,
        on_task_completed=lambda _t: done_event.set(),
    )

    try:
        task = engine.add_download(
            url=url,
            filename="fallback.bin",
            save_dir=str(tmp_path / "downloads"),
            num_connections=8,
            start_immediately=True,
        )
        assert done_event.wait(timeout=15.0)
        assert task.status == DownloadStatus.COMPLETED
        assert hashlib.sha256(task.target_path.read_bytes()).hexdigest() == expected_sha
    finally:
        engine.shutdown()
        server.shutdown()


@pytest.mark.parametrize("ranges,partial", [(True, None), (True, 5), (False, 4096), (True, 4096)])
def test_resume_preserves_bytes(tmp_path, ranges, partial):
    payload = _sample_text(128_000)
    server, url = _start_server(payload, support_range=ranges)
    done = threading.Event()
    engine = DownloadEngine(storage=StorageManager(base_dir=tmp_path / "state"),
                            on_task_completed=lambda _: done.set())
    try:
        task = engine.add_download(url=url, filename="resume.bin", save_dir=str(tmp_path),
                                   total_size=len(payload), supports_range=True, start_immediately=False)
        task.segments = create_segments(len(payload), 1, True)
        task.segments[0].downloaded_bytes = 4096
        if partial is not None:
            task.part_path.write_bytes(payload[:partial])
        engine.start_download(task.id)
        assert done.wait(5), task.error_message
        assert task.target_path.read_bytes() == payload
    finally:
        engine.shutdown()
        server.shutdown()
        server.server_close()


def test_wrong_range_never_published(tmp_path):
    class WrongRange(_make_handler(b"abcd")):
        def do_GET(self):
            self.send_response(206)
            self.send_header("Content-Range", "bytes 1-4/5")
            self.end_headers()
            self.wfile.write(b"bcde")

    server = ThreadingHTTPServer(("127.0.0.1", 0), WrongRange)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    failed = threading.Event()
    engine = DownloadEngine(storage=StorageManager(base_dir=tmp_path / "state"),
                            on_task_error=lambda *_: failed.set())
    try:
        task = engine.add_download(url=f"http://127.0.0.1:{server.server_port}/file",
                                   filename="bad.bin", save_dir=str(tmp_path), start_immediately=True)
        assert failed.wait(5)
        assert "Content-Range" in task.error_message
        assert not task.target_path.exists()
    finally:
        engine.shutdown()
        server.shutdown()
        server.server_close()


def test_queue_reserves_slot_before_worker_runs(tmp_path):
    server, url = _start_server(b"queue test")
    gate = threading.Event()
    done = threading.Event()
    completed = []

    def record(task):
        completed.append(task.filename)
        if len(completed) == 2:
            done.set()

    engine = DownloadEngine(storage=StorageManager(base_dir=tmp_path / "state"),
                            on_task_completed=record)
    try:
        engine.settings.max_concurrent_downloads = 1
        engine._loop.call_soon_threadsafe(gate.wait, 5)
        first, second = [
            engine.add_download(url=url, filename=name, save_dir=str(tmp_path), start_immediately=True)
            for name in ("first.bin", "second.bin")
        ]
        assert first.status == DownloadStatus.CONNECTING
        assert second.status == DownloadStatus.QUEUED
        gate.set()
        assert done.wait(5)
        assert completed == ["first.bin", "second.bin"]
    finally:
        gate.set()
        engine.shutdown()
        server.shutdown()
        server.server_close()


def test_start_queue_drains_duplicate_names_after_failure(tmp_path, monkeypatch):
    data = b"local queue check" * 1024
    server, url = _start_server(data)
    done = threading.Event()
    completed = []

    def record(task):
        completed.append(task.id)
        if len(completed) == 6:
            done.set()

    engine = DownloadEngine(storage=StorageManager(base_dir=tmp_path / "state"),
                            on_task_completed=record)
    try:
        engine.settings.max_concurrent_downloads = 2
        tasks = [engine.add_download(url=url, filename="sample.txt", save_dir=str(tmp_path),
                                     start_immediately=False) for _ in range(7)]
        import idm_downloader.engine as module
        probe = module.probe_url_async

        async def checked_probe(client, address):
            if address.endswith("/unavailable"):
                raise RuntimeError("local test error")
            return await probe(client, address)

        monkeypatch.setattr(module, "probe_url_async", checked_probe)
        tasks[0].url += "/unavailable"
        assert len({t.target_path for t in tasks}) == 7
        engine.start_queue()
        assert done.wait(12), [t.status for t in tasks]
        assert tasks[0].status == DownloadStatus.ERROR
        assert all(t.target_path.read_bytes() == data for t in tasks[1:])
    finally:
        engine.shutdown()
        server.shutdown()
        server.server_close()
