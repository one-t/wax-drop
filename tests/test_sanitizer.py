import pytest

from auto_dj.downloader import make_filename, sanitize_title, split_artist_title


def test_special_chars_replaced():
    assert sanitize_title("Hello/World?") == "Hello_World_"


def test_allowed_chars_kept():
    assert sanitize_title("Hello World-test_1") == "Hello World-test_1"


def test_long_title_truncated():
    result = sanitize_title("x" * 200)
    assert len(result) == 100


def test_unicode_replaced():
    assert sanitize_title("Café ♪ Mix") == "Caf_ _ Mix"


def test_make_filename_format():
    assert make_filename("abc123", "My Song") == "abc123_My Song.mp3"


def test_make_filename_unique_by_video_id():
    assert make_filename("abc123", "Same Title") != make_filename("def456", "Same Title")


def test_make_filename_sanitizes_title():
    assert make_filename("abc123", "A/B?C") == "abc123_A_B_C.mp3"


def test_make_filename_truncates_long_title():
    long_title = "x" * 200
    filename = make_filename("abc123", long_title)
    assert len(filename) == len("abc123_") + 100 + len(".mp3")


def test_make_filename_empty_title():
    # empty title sanitizes to empty string, video_id still anchors the name
    filename = make_filename("abc123", "")
    assert filename.startswith("abc123_")
    assert filename.endswith(".mp3")


@pytest.mark.parametrize("title,expected", [
    ("Daft Punk - One More Time", ("Daft Punk", "One More Time")),
    ("Daft Punk – One More Time", ("Daft Punk", "One More Time")),
    ("Artist — Track - Extended Mix", ("Artist", "Track - Extended Mix")),
    ("Summer Mix 2024", ("Chan", "Summer Mix 2024")),
    ("Jay-Z Live", ("Chan", "Jay-Z Live")),
    (" - Untitled", ("Chan", " - Untitled")),
])
def test_split_artist_title(title, expected):
    assert split_artist_title(title, "Chan") == expected
