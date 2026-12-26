"""
Optimized media serving with on-demand disk-cached responsive WebP variants
and long-lived immutable HTTP Cache-Control headers for content-addressed files.
"""

from __future__ import annotations

import os
import re
from pathlib import Path

from django.conf import settings
from django.core.exceptions import SuspiciousFileOperation
from django.http import FileResponse, Http404
from django.utils._os import safe_join
from django.views.static import serve as django_static_serve

ALLOWED_WIDTHS = (256, 480, 640, 960, 1280, 1600)
RASTER_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
CONTENT_HASH_RE = re.compile(r"(?:^|/)[0-9a-f]{16,64}\.[a-z0-9]+$", re.IGNORECASE)


def _snap_width(raw_w: str | None) -> int | None:
    if not raw_w:
        return None
    try:
        val = int(raw_w)
    except (TypeError, ValueError):
        return None
    if val <= 0:
        return None
    for candidate in ALLOWED_WIDTHS:
        if val <= candidate:
            return candidate
    return ALLOWED_WIDTHS[-1]


def _apply_media_cache_headers(response, rel_path: str, is_variant: bool = False):
    if CONTENT_HASH_RE.search(rel_path):
        response["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        response["Cache-Control"] = "public, max-age=2592000"
    if is_variant:
        response["Vary"] = "Accept"
    return response


def serve_optimized_media(request, path: str):
    """
    Serves files from settings.MEDIA_ROOT with:
    - Optional responsive resize (`?w=480` / `?w=960`) and WebP transcoding (`?fmt=webp`),
      cached atomically on disk under `MEDIA_ROOT/.thumbs/`
    - 1-year `immutable` Cache-Control for SHA-256 content-addressed uploads
    - Safe fallback to standard Django static file serving if Pillow cannot decode a file
    """
    clean_rel = (path or "").lstrip("/")
    if not clean_rel or clean_rel.startswith(".thumbs/") or "/.thumbs/" in clean_rel:
        raise Http404("Media asset not found.")

    try:
        full_path = Path(safe_join(str(settings.MEDIA_ROOT), clean_rel))
    except (SuspiciousFileOperation, ValueError) as exc:
        raise Http404("Invalid media path.") from exc

    if not full_path.is_file():
        raise Http404("Media file does not exist.")

    ext = full_path.suffix.lower()
    target_w = _snap_width(request.GET.get("w"))
    fmt = (request.GET.get("fmt") or "").strip().lower()
    wants_webp = fmt == "webp" or target_w is not None

    if wants_webp and ext in RASTER_EXTENSIONS:
        thumb_rel = f"{clean_rel}_w{target_w or 'orig'}.webp"
        try:
            thumb_path = Path(safe_join(str(settings.MEDIA_ROOT), ".thumbs", thumb_rel))
        except (SuspiciousFileOperation, ValueError):
            thumb_path = None

        if thumb_path is not None:
            try:
                src_mtime = full_path.stat().st_mtime
                needs_build = (
                    not thumb_path.is_file() or thumb_path.stat().st_mtime < src_mtime
                )
                if needs_build:
                    from PIL import Image, ImageOps

                    thumb_path.parent.mkdir(parents=True, exist_ok=True)
                    with Image.open(full_path) as img:
                        img = ImageOps.exif_transpose(img)
                        if img.mode not in ("RGB", "RGBA"):
                            img = img.convert("RGBA" if "A" in img.getbands() else "RGB")
                        if target_w and img.width > target_w:
                            new_h = max(1, round(img.height * (target_w / img.width)))
                            img = img.resize((target_w, new_h), Image.Resampling.LANCZOS)
                        tmp_path = thumb_path.with_name(
                            f".{thumb_path.name}.{os.getpid()}.tmp"
                        )
                        img.save(tmp_path, format="WEBP", quality=80, method=4)
                        os.replace(tmp_path, thumb_path)

                resp = FileResponse(
                    open(thumb_path, "rb"), content_type="image/webp"
                )
                return _apply_media_cache_headers(resp, clean_rel, is_variant=True)
            except Exception:
                # Fall back cleanly to original file if bytes are synthetic/non-raster
                pass

    response = django_static_serve(
        request, clean_rel, document_root=settings.MEDIA_ROOT
    )
    return _apply_media_cache_headers(response, clean_rel, is_variant=False)
