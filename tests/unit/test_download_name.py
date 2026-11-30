"""download_name: Settings template -> yt-dlp output name, checked through yt-dlp itself."""
from yt_dlp import YoutubeDL

from core.downloader import download_name

INFO = {"id": "abc123", "title": "My: video", "channel": "Chan", "upload_date": "20261130", "ext": "mp4"}


def render(template, platform=""):
    return YoutubeDL({"quiet": True}).evaluate_outtmpl(download_name(template, platform), INFO)


def test_default_is_unchanged():
    assert download_name("") == download_name("{title}") == "%(title).150B"
    assert download_name("{title}", "instagram") == "%(title).150B [%(id)s]"


def test_placeholders_and_literal_text():
    assert render("{date} {channel} - {title} 100%") == "2026-11-30 Chan - My: video 100%"


def test_every_name_is_unique_per_video():
    assert render("{channel}") == "Chan [abc123]"
    assert render("{channel} {id}") == "Chan abc123"


def test_no_folders_or_invalid_characters():
    assert render("a/b\\c:{title}") == "a_b_c_My: video"


def test_preview_uses_sample_values():
    assert download_name("{channel}", fields={"channel": "Videl", "id": "x"}) == "Videl [x]"
