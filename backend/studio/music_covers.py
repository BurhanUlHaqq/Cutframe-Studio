"""Normalize private Music Library artwork and load public YouTube covers."""

import hashlib
import re
from io import BytesIO
from urllib.parse import parse_qs, urlsplit

from PIL import Image, ImageOps
from yt_dlp.networking import Request
from yt_dlp.networking.exceptions import RequestError

from shorts_generator.local.network import PlatformDownloader


COVER_LIMIT = 5 * 1024**2
COVER_SIZE = 384
COVER_FORMATS = ("JPEG", "PNG", "WEBP")


class CoverError(ValueError):
    pass


def normalize_cover(raw):
    if not raw or len(raw) > COVER_LIMIT:
        raise CoverError("Choose a cover image up to 5 MB.")
    try:
        with Image.open(BytesIO(raw), formats=COVER_FORMATS) as original:
            if original.width * original.height > 20_000_000:
                raise CoverError("Choose an image with at most 20 megapixels.")
            cover = ImageOps.fit(ImageOps.exif_transpose(original).convert("RGB"),
                                 (COVER_SIZE, COVER_SIZE), method=Image.Resampling.LANCZOS)
            result = BytesIO()
            cover.save(result, format="JPEG", quality=85, optimize=True)
            return result.getvalue()
    except (OSError, Image.DecompressionBombError) as exc:
        raise CoverError("Choose a readable JPG, PNG, or WebP image.") from exc


def cover_fields(content):
    return {"cover_image": content,
            "cover_revision": hashlib.sha256(content).hexdigest()[:16] if content is not None else ""}


def youtube_cover(source_url, *, timeout=4):
    source = urlsplit(source_url)
    video_id = parse_qs(source.query).get("v", [""])[0]
    if source.scheme != "https" or source.netloc != "www.youtube.com" or source.path != "/watch" or not re.fullmatch(
        r"[A-Za-z0-9_-]{11}", video_id,
    ):
        raise CoverError("This track has no YouTube source.")

    image_url = f"https://i.ytimg.com/vi/{video_id}/hqdefault.jpg"
    try:
        with PlatformDownloader({"quiet": True, "proxy": "", "socket_timeout": timeout}, ("youtube",)) as client:
            with client.urlopen(Request(image_url)) as response:
                return normalize_cover(response.read(COVER_LIMIT + 1))
    except (OSError, RequestError, CoverError) as exc:
        raise CoverError("The YouTube thumbnail is unavailable. You can upload a cover image instead.") from exc
