"""Unit tests for pre-download URL heuristics and magic-byte security checks."""

from pathlib import Path

from idm_downloader.security import check_url_safety, compute_sha256


def test_disguised_double_extension_flagged_as_danger():
    report = check_url_safety(
        "https://example.com/free_movie.mp4.exe",
        filename="free_movie.mp4.exe",
    )
    assert report.level == "DANGER"
    assert any("Disguised executable" in w for w in report.warnings)


def test_executable_mime_mismatch_flagged_as_danger():
    report = check_url_safety(
        "https://example.com/video.mp4",
        filename="video.mp4",
        content_type="application/x-msdownload",
    )
    assert report.level == "DANGER"


def test_normal_https_mp4_is_safe():
    report = check_url_safety(
        "https://cdn.example.com/trailer.mp4",
        filename="trailer.mp4",
        content_type="video/mp4",
    )
    assert report.level == "SAFE"
    assert report.warnings == []


def test_compute_sha256(tmp_path: Path):
    f = tmp_path / "sample.bin"
    f.write_bytes(b"hello-world")
    digest = compute_sha256(f)
    assert len(digest) == 64
