"""yt-dlp entry called from Kotlin via Chaquopy."""
import json
import os
import re
import tempfile
import time
import urllib.request

import yt_dlp


def _fix_instagram_stories():
    """Instagram's story request answers HTTP 500 since autumn 2026 and yt-dlp
    reports that as "You need to log in", even with good cookies (yt-dlp issue
    17755). The signed-in story page carries the same stories, so read them from
    there. yt-dlp also drops picture stories; these keep them, with no formats,
    so the picture is saved like a Pinterest picture pin.
    ponytail: remove once a yt-dlp release fixes stories. Keep in step with
    core/downloader.py in the desktop app."""
    from yt_dlp.extractor.instagram import InstagramStoryIE, _pk_to_id
    from yt_dlp.utils import ExtractorError
    original = InstagramStoryIE._real_extract
    if getattr(original, "videl", False):
        return

    def _real_extract(self, url):
        try:
            return original(self, url)
        except ExtractorError as e:
            if "You need to log in to access this content" not in str(e):
                raise
            error = e
        username, story_id = self._match_valid_url(url).group("user", "id")
        page = self._download_webpage(url, story_id or username, "Reading the story page",
                                      impersonate=self._can_impersonate and self._is_web_app)
        entries = []
        for m in re.finditer(r'"xdt_api__v1__feed__reels_media":', page):
            try:
                data = json.JSONDecoder().raw_decode(page, m.end())[0]
            except ValueError:
                continue
            for reel in data.get("reels_media") or []:
                user = reel.get("user") or {}
                for item in reel.get("items") or []:
                    entries.append({"uploader": user.get("full_name"), "uploader_id": user.get("pk"),
                                    **self._extract_product(item),
                                    "title": f"{user.get('username') or username} story"})
        if not entries:
            raise error
        if story_id and not self._yes_playlist(username, story_id):
            entry = next((x for x in entries if x.get("id") == _pk_to_id(story_id)), None)
            if not entry:
                raise ExtractorError("This story is no longer available: stories last 24 hours.", expected=True)
            return entry
        return self.playlist_result(entries, story_id, f"Story by {username}")

    _real_extract.videl = True
    InstagramStoryIE._real_extract = _real_extract


_fix_instagram_stories()


def _cookie_file(url, cookies):
    """The Instagram session from the app's sign-in screen ("name=value; ..."
    from Android's CookieManager) as a cookies file for yt-dlp, or None.
    The caller deletes it."""
    if not cookies or "instagram.com" not in url:
        return None
    fd, path = tempfile.mkstemp(suffix=".txt")
    expires = int(time.time()) + 365 * 86400
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("# Netscape HTTP Cookie File\n")
        for pair in cookies.split(";"):
            name, _, value = pair.strip().partition("=")
            if name:
                f.write(f".instagram.com\tTRUE\t/\tTRUE\t{expires}\t{name}\t{value}\n")
    return path


def _with_cookies(fn, url, cookies, *args):
    path = _cookie_file(url, cookies)
    try:
        return fn(url, *args, path)
    finally:
        if path:
            try:
                os.remove(path)
            except OSError:
                pass


# ---------------------------------------------------------------------------
# Spotify. yt-dlp refuses Spotify (DRM), so, like the desktop app
# (core/downloader.py, keep the two in step), read the track list from the
# public embed page and let the app download each song from a YouTube search.
# ---------------------------------------------------------------------------

_SPOTIFY_RE = re.compile(r"open\.spotify\.com/(?:intl-[a-z]{2}/)?(track|album|playlist)/([A-Za-z0-9]+)")
_UA = {"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/157.0 Mobile Safari/537.36"}


def _get(url, limit=None):
    with urllib.request.urlopen(urllib.request.Request(url, headers=_UA), timeout=20) as r:
        return r.read(limit).decode("utf-8", errors="replace")


def _safe_name(text):
    """Strip characters filesystems forbid, collapse whitespace."""
    return re.sub(r"\s+", " ", re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", text)).strip(" .") or "track"


def spotify_tracks(url):
    """(collection name, [track dicts]) for a Spotify track, album or playlist link."""
    m = _SPOTIFY_RE.search(url)
    if not m:
        raise ValueError("Paste a Spotify track, album or playlist link.")
    page = _get(f"https://open.spotify.com/embed/{m.group(1)}/{m.group(2)}")
    nd = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', page, re.DOTALL)
    try:
        entity = json.loads(nd.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    except Exception:
        raise ValueError("Couldn't read this Spotify link. Check that it's public and try again.")

    name = (entity.get("title") or entity.get("name") or "").strip()
    images = (entity.get("visualIdentity") or {}).get("image") or []
    cover = max(images, key=lambda i: (i.get("maxWidth") or 0) * (i.get("maxHeight") or 0)).get("url", "") if images else ""
    is_album = (entity.get("type") or "").lower() == "album"

    raw = entity.get("trackList") or []
    if raw:   # album or playlist
        items = [((t.get("title") or "").strip(), (t.get("subtitle") or "").strip(), name if is_album else "")
                 for t in raw]
    else:     # single track: the embed has no album name, the track page does
        artist = ", ".join(a["name"].strip() for a in entity.get("artists") or [] if a.get("name")) \
            or (entity.get("subtitle") or "").strip()
        album = ""
        try:
            desc = re.search(r'<meta property="og:description" content="([^"]*)"', _get(url, 524288))
            parts = [p.strip() for p in re.split(r"[·•|]", desc.group(1)) if p.strip()] if desc else []
            if len(parts) >= 2 and parts[1].lower() not in ("song", "single", "album"):
                album = parts[1]
        except Exception:
            pass   # enrichment only
        items = [(name, artist, album)]

    tracks = []
    total = len(items)
    for n, (title, artist, album) in enumerate(items, 1):
        title, artist = title.replace("\xa0", " "), artist.replace("\xa0", " ")   # Spotify joins artists with NBSPs
        if not title:
            continue
        label = f"{artist} - {title}" if artist else title
        tracks.append({
            "name": label,
            "file": _safe_name(f"{n:02d} - {label}" if album and total > 1 else label),
            "query": f"ytsearch1:{label}",
            "title": title, "artist": artist, "album": album,
            "track": n if total > 1 else 0,
            "cover": cover,
        })
    if not tracks:
        raise ValueError("This Spotify link has no tracks.")
    return name, tracks


def list_formats(url, cookies=""):
    """Return {title, duration, formats, stream_url}, plus "spotify": [tracks] for Spotify links."""
    return _with_cookies(_list_formats, url, cookies)


def _list_formats(url, cookiefile):
    if _SPOTIFY_RE.search(url):
        name, tracks = spotify_tracks(url)
        return json.dumps({"title": name or tracks[0]["name"], "duration": 0, "formats": [], "stream_url": "",
                           "spotify": tracks})
    # ignore_no_formats_error: a Pinterest pin that is only a picture has no
    # formats; it is reported as "image" and saved by download() below.
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "ignore_no_formats_error": True,
            "cookiefile": cookiefile}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
        if not info.get("formats"):
            if not info.get("thumbnails"):
                raise ValueError("No video or picture found at this link.")
            return json.dumps({"title": info.get("title") or "", "duration": 0, "formats": [],
                               "stream_url": "", "image": True})
        out = []
        for f in info.get("formats", []):
            out.append({
                "format_id": f.get("format_id", ""),
                "ext": f.get("ext", ""),
                "resolution": f.get("resolution") or (
                    f"{f.get('width','?')}x{f.get('height','?')}"
                    if f.get("width") else "audio"),
                "fps": f.get("fps") or 0,
                "height": f.get("height") or 0,
                "filesize": f.get("filesize") or f.get("filesize_approx") or 0,
                "vcodec": f.get("vcodec", ""),
                "acodec": f.get("acodec", ""),
                "note": f.get("format_note", ""),
                "tbr": f.get("tbr") or 0,
            })

        # Best muxed stream URL for in-app preview (video+audio in one stream).
        # Falls back to best video-only if no muxed stream exists.
        stream_url = ""
        formats = info.get("formats", [])
        # prefer muxed (has both v+a codec)
        muxed = [
            f for f in formats
            if f.get("vcodec") not in ("none", "", None)
            and f.get("acodec") not in ("none", "", None)
        ]
        if muxed:
            best = max(muxed, key=lambda f: f.get("tbr") or 0)
            stream_url = best.get("url", "")
        elif formats:
            # fallback: highest tbr video-only
            best = max(formats, key=lambda f: f.get("tbr") or 0)
            stream_url = best.get("url", "")

        return json.dumps({
            "title": info.get("title", ""),
            "duration": info.get("duration", 0),
            "formats": out,
            "stream_url": stream_url,
        })


_WHOLE_FILE = "[protocol!*=m3u8][protocol!*=dash]"   # a format sent as one file


class _Log:
    """Keeps yt-dlp quiet but remembers why pieces of a stream failed, so the
    error the app shows says why ("The downloaded file is empty" alone doesn't)."""

    def __init__(self):
        self.why = ""

    def debug(self, msg):
        if "Got error" in msg:
            self.why = msg.replace("[download] ", "").strip()

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


def _save_image(url, opts):
    """A link with a picture and no video (a Pinterest picture pin): save its
    largest image, which yt-dlp lists as the thumbnails (as core/downloader.py does)."""
    opts = {**opts, "ignore_no_formats_error": True, "skip_download": True, "writethumbnail": True}
    opts.pop("format", None)
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
    path = next((t["filepath"] for t in info.get("thumbnails") or [] if t.get("filepath")), None)
    if not path:
        raise ValueError("No video or picture found at this link.")
    return path


def download(url, out_dir, fmt, callback, cookies=""):
    """Download one format and return its path, or "" when an audio-only
    selector ("ba...") finds no separate audio stream.

    The app fetches video and audio in parallel and muxes them with FFmpeg. That
    breaks on sites built unlike YouTube: X serves video and audio both as .mp4
    (so the two files had the same name and collided), and many X posts have no
    audio-only stream at all because every file already has sound. So parts are
    named .video/.audio, a file with both keeps the plain name, and a missing
    audio stream is not an error: the video already has it.
    """
    return _with_cookies(_download, url, cookies, out_dir, fmt, callback)


def _download(url, out_dir, fmt, callback, cookiefile):
    os.makedirs(out_dir, exist_ok=True)

    def hook(d):
        if d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            done = d.get("downloaded_bytes") or 0
            pct = (done / total * 100.0) if total else 0.0
            speed = d.get("_speed_str") or ""
            try:
                callback.on_progress(float(pct), str(speed))
            except Exception:
                pass

    log = _Log()
    opts = {
        "format": fmt,
        "outtmpl": os.path.join(out_dir, "%(title).150B [%(id)s].%(ext)s"),
        "progress_hooks": [hook],
        "noplaylist": True,
        "quiet": True,
        "no_warnings": True,
        "logger": log,
        "concurrent_fragment_downloads": 16,
        "retries": 10,
        "fragment_retries": 10,
        "buffersize": 1024 * 64,
        "throttledratelimit": None,
        "ratelimit": None,
        "socket_timeout": 20,
        "cookiefile": cookiefile,
    }

    with yt_dlp.YoutubeDL(opts) as ydl:
        try:
            info = ydl.extract_info(url, download=False)   # picks the format, downloads nothing
        except yt_dlp.utils.DownloadError as e:
            if fmt.startswith("ba") and ("Requested format is not available" in str(e)
                                         or "No video formats found" in str(e)):
                return ""
            if "No video formats found" in str(e):   # a picture pin: save the picture
                return _save_image(url, opts)
            raise
        if info.get("_type") == "playlist":   # a "ytsearch1:" query (Spotify songs) wraps its one match
            entries = [e for e in info.get("entries") or [] if e]
            if not entries:
                raise ValueError("No match found on YouTube.")
            info = entries[0]
        # An unknown codec (None) counts as present: X labels nothing on its MP4s.
        part = ".audio" if info.get("vcodec") == "none" else ".video" if info.get("acodec") == "none" else ""
        ydl.params["outtmpl"] = {"default": os.path.join(out_dir, "%(title).150B [%(id)s]" + part + ".%(ext)s")}
        try:
            ydl.process_info(info)
        except yt_dlp.utils.DownloadError as e:
            # Every piece of a stream sent in pieces (HLS, DASH) came back empty,
            # as when a site refuses the pieces to this connection. Try once more
            # with a format sent as one file; with none, keep this error.
            if "downloaded file is empty" not in str(e):
                raise
            why = f"{e}\nWhy: {log.why or 'no reason given'}"
            if _WHOLE_FILE in fmt:
                raise yt_dlp.utils.DownloadError(why) from None
            kind = "ba" if info.get("vcodec") == "none" else "bv*"
            whole = "/".join(alt + _WHOLE_FILE for alt in fmt.split("/")) + "/" + kind + _WHOLE_FILE
            try:
                path = _download(url, out_dir, whole, callback, cookiefile)
            except yt_dlp.utils.DownloadError as e2:
                raise yt_dlp.utils.DownloadError(f"{why}\nAs one file: {e2}") from None
            if not path:   # an audio-only choice with no single-file audio
                raise yt_dlp.utils.DownloadError(why) from None
            return path
        return ydl.prepare_filename(info)
