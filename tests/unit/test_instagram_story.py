"""Instagram stories: yt-dlp's story request fails ("You need to log in") even
with good cookies, so core.downloader reads the stories from the story page."""
import json

import pytest
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError

import core.downloader  # noqa: F401  (applies the fix)
from yt_dlp.extractor.instagram import InstagramStoryIE

VIDEO = {"pk": "4058812920350692813", "code": "DhTzNi3RNXN", "media_type": 2, "taken_at": 1766600000,
         "video_versions": [{"type": 101, "url": "https://example.com/v.mp4", "width": 1080, "height": 1920}],
         "image_versions2": {"candidates": [{"url": "https://example.com/v.jpg", "width": 1080, "height": 1920}]}}
PICTURE = {"pk": "4058733655663896240", "code": "DhThMF3xOaw", "media_type": 1, "taken_at": 1766600000,
           "image_versions2": {"candidates": [{"url": "https://example.com/p.jpg", "width": 1290, "height": 2293}]}}


def page(items):
    data = {"reels_media": [{"id": "10", "user": {"pk": "10", "username": "nba", "full_name": "NBA"},
                             "items": items}]}
    return f'<script data-sjs>{{"xdt_api__v1__feed__reels_media":{json.dumps(data)},"xdt_viewer":{{}}}}</script>'


@pytest.fixture
def story(monkeypatch):
    monkeypatch.setattr(InstagramStoryIE, "_download_webpage", lambda self, *a, **k: page([VIDEO, PICTURE]))
    # Instagram's story request fails (HTTP 500, read with fatal=False): yt-dlp says "log in".
    monkeypatch.setattr(InstagramStoryIE, "_download_json", lambda self, *a, **k: None)

    def extract(url, **opts):
        with YoutubeDL({"quiet": True, "noplaylist": True, **opts}) as ydl:
            return ydl.extract_info(url, download=False, process=False)
    return extract


def test_a_video_story_is_read_from_the_page(story):
    info = story("https://www.instagram.com/stories/nba/4058812920350692813/?igsh=x")
    assert info["id"] == "DhTzNi3RNXN"
    assert info["title"] == "nba story"
    assert info["formats"][0]["url"] == "https://example.com/v.mp4"


def test_a_picture_story_comes_back_with_its_picture(story):
    info = story("https://www.instagram.com/stories/nba/4058733655663896240/")
    assert not info.get("formats")   # saved like a Pinterest picture pin
    assert info["thumbnails"][-1]["url"] == "https://example.com/p.jpg"


def test_an_expired_story_says_so(story):
    with pytest.raises(DownloadError, match="no longer available"):
        story("https://www.instagram.com/stories/nba/1234/")


def test_a_link_without_a_story_id_gives_every_story(story):
    info = story("https://www.instagram.com/stories/nba/")
    assert [e["id"] for e in info["entries"]] == ["DhTzNi3RNXN", "DhThMF3xOaw"]
