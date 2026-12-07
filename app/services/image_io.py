"""Image loading service: filesystem / clipboard / web / drag&drop.

Extracted from MainWindow (which mixed UI + IO + network). Pure functions
testable without Qt, except qimage_to_pil which lives in ui.qt_image.
"""

from __future__ import annotations

import base64
import io
import urllib.request
from pathlib import Path

from PIL import Image

from app.dnd import is_image_data_url
from app.safety import MAX_BYTES, TooBigError, check_image, check_path


def decode_keep_alpha(fp_or_bytes) -> Image.Image:
    """Decode keeping alpha only when some pixel is actually transparent.

    Opaque inputs (JPEG, opaque PNG, WebP without alpha) stay RGB so the
    default path is byte-identical; transparent ones become RGBA.
    """
    img = Image.open(fp_or_bytes)
    img.load()
    if "A" in img.getbands() and img.getchannel("A").getextrema()[0] < 255:
        return img.convert("RGBA")
    return img.convert("RGB")


def load_path(path: Path) -> Image.Image:
    """Valida header primero (anti decompression-bomb) y decodifica."""
    check_path(path)
    img = decode_keep_alpha(path)
    check_image(img)
    return img


def download_image(url: str, max_bytes: int = MAX_BYTES, timeout: int = 15) -> tuple[Image.Image, int]:
    """Download an http(s) image. Returns (PIL, bytes). Validates content-type."""
    req = urllib.request.Request(url, headers={"User-Agent": "TRAKKART/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        ctype = (resp.headers.get_content_type() or "").lower()
        if not (ctype.startswith("image/") or "octet-stream" in ctype):
            raise ValueError(f"URL is not an image ({ctype or 'unknown'})")
        data = resp.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise TooBigError(f"download exceeds {max_bytes // 1_000_000}MB")
    img = decode_keep_alpha(io.BytesIO(data))
    check_image(img)
    return img, len(data)


def decode_data_url(url: str) -> tuple[Image.Image, int]:
    """Decode data:image/...;base64 offline. Returns (PIL, byte count)."""
    if not is_image_data_url(url):
        raise ValueError("not a data:image")
    _, _, payload = url.partition(",")
    if not payload:
        raise ValueError("empty data URL")
    data = base64.b64decode(payload, validate=True)
    if len(data) > MAX_BYTES:
        raise TooBigError(f"image exceeds {MAX_BYTES // 1_000_000}MB")
    img = decode_keep_alpha(io.BytesIO(data))
    check_image(img)
    return img, len(data)


__all__ = ["load_path", "download_image", "decode_data_url", "decode_keep_alpha"]
