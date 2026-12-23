"""Wallhaven (wallhaven.cc) for Seasons: searches its public API and downloads wallpapers.

No account and no key: what Wallhaven shows anyone without signing in. Every category (general, anime, people), only pictures
marked safe for work (purity=100: the others need an account), wide ones (ratios=landscape). They are downloaded by the
person, on their own computer; Kinobu ships none. Nothing personal is sent (a plain User-Agent)."""

import http.client
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from contextlib import suppress
from pathlib import Path

from kinobu import whole

SAFE = "https://"                              # nothing is asked, nor followed, without it
API = f"{SAFE}wallhaven.cc/api/v1"
AGENT = "Kinobu-Seasons/0.1"
TIMEOUT, LONGEST, MOST = 20, 300, 64 << 20     # seconds without a word and in all; bytes of one answer (its largest pictures have 20 MB)
CACHE = os.path.join(os.path.expanduser("~"), ".cache", "kinobu", "wallhaven")
MONTH = 30 * 86400
SORTINGS = ("random", "relevance", "toplist", "date_added", "favorites")
# The colours Wallhaven can search by (its own fixed list)
COLOURS = ("660000", "990000", "cc0000", "cc3333", "ea4c88", "993399", "663399", "333399", "0066cc",
           "0099cc", "66cccc", "77cc33", "669900", "336600", "666600", "999900", "cccc33", "ffff00",
           "ffcc33", "ff9900", "ff6600", "cc6633", "996633", "663300", "000000", "999999", "cccccc",
           "ffffff", "424153")


class WallhavenError(Exception):
    """What went wrong, in English, and the key of its text in the language of the window."""

    def __init__(self, key: str, text: str) -> None:
        """`key`: of the section "seasons" of files/i18n."""
        super().__init__(text)
        self.key = key


def odd(why: str = "Wallhaven sent something unexpected") -> WallhavenError:
    """An answer that is not what it should be."""
    return WallhavenError("wh_odd", why)


class OnlySafe(urllib.request.HTTPRedirectHandler):
    """Goes where a site sends, but never out of HTTPS."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        """The next request, or none."""
        if not newurl.startswith(SAFE):
            raise odd()
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def through(url: str) -> list[urllib.request.ProxyHandler]:
    """The proxy that GNOME's Settings say for an address, as in a school: an app has none in its environment. One of SOCKS is not
    understood here, and then it is asked for without it."""
    from gi.repository import Gio, GLib
    try:
        proxies = Gio.ProxyResolver.get_default().lookup(url, None)
    except GLib.Error:
        proxies = []
    return [urllib.request.ProxyHandler({"https": one}) for one in proxies if one.startswith("http://")][:1]


def _get(url: str) -> tuple[bytes, str]:
    """What an address gives, whole, and what kind of thing it is."""
    if not url.startswith(SAFE):
        raise odd()
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    data, end = bytearray(), time.monotonic() + LONGEST
    try:
        with urllib.request.build_opener(OnlySafe, *through(url)).open(request, timeout=TIMEOUT) as response:
            while piece := response.read1(1 << 16):
                data += piece
                if len(data) > MOST or time.monotonic() > end:
                    raise odd("what Wallhaven sent has no end")
            if response.length:                # cut in the middle: read1 does not say so
                raise http.client.IncompleteRead(bytes(data), response.length)
            return bytes(data), response.headers.get("Content-Type", "")
    except urllib.error.HTTPError as error:
        if error.code == 429:
            raise WallhavenError("wh_busy", "too many searches in a minute: wait a moment") from error
        raise odd(f"Wallhaven answered {error.code}") from error
    except (OSError, http.client.HTTPException) as error:
        raise WallhavenError("wh_offline", "no connection to wallhaven.cc") from error


def _json(url: str) -> dict:
    """The answer of its API."""
    try:
        said = json.loads(_get(url)[0])
    except ValueError as error:
        raise odd() from error
    if not isinstance(said, dict):
        raise odd()
    return said


def _picture(item: dict) -> dict | None:
    """One of them: id, url (its page), path (the file), thumb, resolution, size and type; None for one that is not to be shown.
    A second look: only safe pictures, only over HTTPS."""
    name, thumbs = str(item.get("id")), item.get("thumbs") or {}
    urls = {"url": item.get("url"), "path": item.get("path"), "thumb": thumbs.get("large")}
    urls = {key: value if isinstance(value, str) and value.startswith(SAFE) else "" for key, value in urls.items()}
    if item.get("purity") != "sfw" or not urls["path"] or not re.fullmatch(r"[A-Za-z0-9]{4,12}", name):
        return None
    return {"id": name, **urls, "resolution": str(item.get("resolution") or ""), "size": int(item.get("file_size") or 0),
            "type": str(item.get("file_type") or "")}


def search(query: str = "", sorting: str = "random", page: int = 1, seed: str = "", colour: str = "",
           atleast: str = "1920x1080") -> tuple[list[dict], tuple[int, str] | None]:
    """One page of results: (pictures, next), where next is (page, seed), or None at the end."""
    if sorting not in SORTINGS:
        raise ValueError(f"sorting must be one of {', '.join(SORTINGS)}")
    asked = {"categories": "111", "purity": "100", "ratios": "landscape", "sorting": sorting, "page": str(max(1, int(page)))}
    if query.strip():
        asked["q"] = query.strip()[:100]
    if seed and re.fullmatch(r"[A-Za-z0-9]{6}", seed):
        asked["seed"] = seed
    if colour and colour.lower().lstrip("#") in COLOURS:
        asked["colors"] = colour.lower().lstrip("#")
    if atleast and re.fullmatch(r"\d{3,5}x\d{3,5}", atleast):
        asked["atleast"] = atleast
    said = _json(f"{API}/search?{urllib.parse.urlencode(asked)}")
    try:
        pictures = [picture for item in said.get("data") or [] if (picture := _picture(item))]
        meta = said.get("meta") or {}
        here, last, seed = int(meta.get("current_page") or 1), int(meta.get("last_page") or 1), str(meta.get("seed") or "")
    except (AttributeError, TypeError, ValueError) as error:
        raise odd() from error
    return pictures, (here + 1, seed) if here < last else None


def picture(wallhaven_id: str) -> dict:
    """One picture by its id (the end of its page's address: wallhaven.cc/w/<id>)."""
    if not re.fullmatch(r"[A-Za-z0-9]{4,12}", wallhaven_id or ""):
        raise odd(f"'{wallhaven_id}' is not a Wallhaven id")
    try:
        found = _picture(_json(f"{API}/w/{wallhaven_id}").get("data") or {})
    except (AttributeError, TypeError, ValueError) as error:
        raise odd() from error
    if not found:
        raise odd(f"{wallhaven_id} is not available")
    return found


def there(path: str) -> bool:
    """True for a picture that is there. One that a power cut left empty is not."""
    return os.path.isfile(path) and os.path.getsize(path) > 0


def _write(raw: bytes, dest: str) -> str:
    """A picture in its place, whole and on the disk; its path."""
    try:
        whole.write(dest, raw)
    except OSError as error:
        raise WallhavenError("wh_unsaved", f"the picture could not be saved: {error.strerror}") from error
    return dest


def _save(url: str, dest: str) -> str:
    """The picture of an address in a file, asked for only if it is not there; its path."""
    if there(dest):
        return dest
    raw, kind = _get(url)
    if not kind.startswith("image/"):
        raise odd("the file is not a picture")
    return _write(raw, dest)


def _name(picture: dict) -> str:
    """The name of its file."""
    ending = os.path.splitext(urllib.parse.urlparse(picture["path"]).path)[1].lower()
    return f"wallhaven-{picture['id']}{ending if ending in ('.jpg', '.jpeg', '.png', '.webp') else '.jpg'}"


def thumbnail(picture: dict) -> str:
    """The small one, kept in the cache folder."""
    return _save(picture["thumb"], os.path.join(CACHE, "thumbs", f"{picture['id']}.jpg"))


def full(picture: dict) -> str:
    """The full picture in the cache folder, to look at it closely before using it."""
    return _save(picture["path"], os.path.join(CACHE, "full", _name(picture)))


def download(picture: dict, folder: str) -> str:
    """The full picture, saved as wallhaven-<id>.<ext> in a folder: the one that is there, or that was looked at before, if any."""
    dest, seen = os.path.join(folder, _name(picture)), os.path.join(CACHE, "full", _name(picture))
    if not there(dest) and there(seen):
        return _write(Path(seen).read_bytes(), dest)
    return _save(picture["path"], dest)


def tidy() -> None:
    """Out of the cache what was looked at more than a month ago: it would grow for ever, and it tells what was searched."""
    for folder, _, names in os.walk(CACHE):
        for path in (os.path.join(folder, name) for name in names):
            with suppress(OSError):
                if os.path.getmtime(path) < time.time() - MONTH:
                    os.unlink(path)
