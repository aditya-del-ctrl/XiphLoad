"""Unit tests for data models, segment splitting, and formatting helpers."""

from idm_downloader.models import (
    DownloadCategory,
    create_segments,
    detect_category,
    ensure_filename_extension,
    extract_filename_from_cd,
    extract_filename_from_url,
    format_bytes,
    format_eta,
    sanitize_filename,
)


def test_detect_category():
    assert detect_category("ubuntu.iso") == DownloadCategory.COMPRESSED
    assert detect_category("setup.exe") == DownloadCategory.PROGRAMS
    assert detect_category("movie.mkv") == DownloadCategory.VIDEOS
    assert detect_category("track.flac") == DownloadCategory.MUSIC
    assert detect_category("wallpaper.png") == DownloadCategory.IMAGES
    assert detect_category("report.pdf") == DownloadCategory.DOCUMENTS
    assert detect_category("data.xyz") == DownloadCategory.OTHER


def test_create_segments_splits_evenly():
    segs = create_segments(total_size=4_000_000, num_connections=4, supports_range=True)
    assert len(segs) == 4
    assert segs[0].start_byte == 0
    assert segs[-1].end_byte == 3_999_999
    total_covered = sum(s.total_bytes for s in segs)
    assert total_covered == 4_000_000
    for i in range(len(segs) - 1):
        assert segs[i].end_byte + 1 == segs[i + 1].start_byte


def test_create_segments_respects_no_range():
    segs = create_segments(total_size=5_000_000, num_connections=8, supports_range=False)
    assert len(segs) == 1
    assert segs[0].start_byte == 0
    assert segs[0].end_byte == 4_999_999


def test_create_segments_small_file_caps_connections():
    segs = create_segments(
        total_size=300_000, num_connections=8, supports_range=True, min_chunk_size=262_144
    )
    assert len(segs) == 1


def test_filename_extraction_and_sanitization():
    assert extract_filename_from_cd('attachment; filename="my file.zip"') == "my file.zip"
    assert extract_filename_from_cd("attachment; filename*=UTF-8''hello%20world.pdf") == "hello world.pdf"
    assert extract_filename_from_url("https://example.com/files/archive.tar.gz?token=123") == "archive.tar.gz"
    assert sanitize_filename('bad:name*?.txt') == "bad_name__.txt"


def test_formatters():
    assert format_bytes(512) == "512 B"
    assert format_bytes(1024) == "1.00 KB"
    assert format_eta(65) == "01:05"
    assert format_eta(3661) == "1:01:01"


def test_ensure_filename_extension():
    assert ensure_filename_extension("videoplayback", "video/mp4") == "videoplayback.mp4"
    assert (
        ensure_filename_extension(
            "videoplayback",
            "application/octet-stream",
            "https://example.com/videoplayback?mime=video%2Fmp4&id=123",
        )
        == "videoplayback.mp4"
    )
    assert (
        ensure_filename_extension(
            "image",
            "",
            "https://pbs.twimg.com/media/abc?format=png&name=large",
        )
        == "image.png"
    )
    assert ensure_filename_extension("already.mp4", "video/webm") == "already.mp4"
