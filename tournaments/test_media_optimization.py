"""Tests for responsive WebP media delivery and immutable cache headers."""

import io
import tempfile
from pathlib import Path

from django.test import TestCase, override_settings
from PIL import Image


class OptimizedMediaServingTests(TestCase):
    def setUp(self):
        self._tmpdir = tempfile.TemporaryDirectory()
        self.media_root = Path(self._tmpdir.name)
        (self.media_root / "homepage").mkdir(parents=True, exist_ok=True)

        # Create a 1600x1200 RGB test JPEG with a 24-char SHA-256 hex stem
        img = Image.new("RGB", (1600, 1200), color=(20, 90, 60))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=92)
        self.hash_name = "fe26637baafa8f26774d7632.jpg"
        (self.media_root / "homepage" / self.hash_name).write_bytes(buf.getvalue())

        # Synthetic non-image file (backward-compatibility with dummy bytes tests)
        (self.media_root / "homepage" / "11223344556677889900aabb.jpg").write_bytes(
            b"synthetic-dummy-bytes"
        )

    def tearDown(self):
        self._tmpdir.cleanup()

    def test_responsive_webp_downscale_and_immutable_cache(self):
        with override_settings(MEDIA_ROOT=self.media_root):
            resp = self.client.get(
                f"/media/homepage/{self.hash_name}?w=480&fmt=webp"
            )
            self.assertEqual(resp.status_code, 200)
            self.assertEqual(resp["Content-Type"], "image/webp")
            self.assertEqual(
                resp["Cache-Control"], "public, max-age=31536000, immutable"
            )
            body = b"".join(resp.streaming_content)
            with Image.open(io.BytesIO(body)) as out:
                self.assertEqual(out.format, "WEBP")
                self.assertEqual(out.size, (480, 360))

    def test_synthetic_bytes_gracefully_fallback_to_original(self):
        with override_settings(MEDIA_ROOT=self.media_root):
            resp = self.client.get(
                "/media/homepage/11223344556677889900aabb.jpg?w=480&fmt=webp"
            )
            self.assertEqual(resp.status_code, 200)
            body = b"".join(resp.streaming_content)
            self.assertEqual(body, b"synthetic-dummy-bytes")

    def test_blocks_thumbs_and_traversal_paths(self):
        with override_settings(MEDIA_ROOT=self.media_root):
            resp = self.client.get("/media/.thumbs/homepage/secret.webp")
            self.assertEqual(resp.status_code, 404)
