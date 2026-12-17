"""Seedream 参考图目录、Ark 客户端与本地像素处理流水线测试。"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from collections import Counter
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image, ImageDraw

from pixel_forge.ai_catalog import AI_CATALOG, validate_ai_catalog
from pixel_forge.ai_pipeline import (
    build_ai_pack,
    generate_references,
    reference_path,
)
from pixel_forge.ai_processor import pixelate_reference
from pixel_forge.ark_client import ArkImageClient
from pixel_forge.generator import verify_pack


def _write_synthetic_reference(root: Path, index: int) -> tuple[Path, Path]:
    """生成供离线测试使用的透明参考图，不依赖真实接口。"""

    reference = AI_CATALOG[index]
    image_path = reference_path(root, reference)
    image_path.parent.mkdir(parents=True, exist_ok=True)
    canvas = Image.new("RGBA", (512, 512), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    shifts = ((0, 0), (0, 1), (1, 0), (1, 1))
    dx, dy = shifts[index % len(shifts)]
    dark = (24 + index * 3 % 30, 22, 30 + index * 5 % 35, 255)
    base = (70 + index * 11 % 130, 105 + index * 7 % 110, 180 - index * 5 % 100, 255)
    light = (245, 205 + index * 3 % 35, 92 + index * 7 % 90, 255)
    accent = (236 - index * 4 % 80, 72 + index * 9 % 120, 90 + index * 13 % 120, 255)

    outline = [
        (256 + dx * 8, 54),
        (382 + dx * 5, 178),
        (340, 448 - dy * 5),
        (174, 448 - dy * 5),
        (130 - dx * 5, 178),
    ]
    inner = [(256, 93), (343, 190), (310, 412), (202, 412), (169, 190)]
    draw.polygon(outline, fill=dark)
    draw.polygon(inner, fill=base)
    draw.polygon([(256, 93), (343, 190), (256, 236), (169, 190)], fill=light)
    draw.ellipse((220 + dx * 18, 250 + dy * 14, 294 + dx * 18, 324 + dy * 14), fill=accent)
    draw.rectangle((190, 354, 322, 382), fill=accent)
    image_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(image_path, format="PNG", optimize=True)
    digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
    metadata = {
        "provider": "volcengine-ark",
        "endpoint": "https://example.invalid/api/v3/images/generations",
        "model": "doubao-seedream-5-5-261028",
        "prompt": reference.prompt,
        "request": {
            "size": "2K",
            "response_format": "url",
            "output_format": "png",
            "background": "transparent",
            "stream": False,
            "watermark": False,
        },
        "image": {
            "file": image_path.name,
            "width": 512,
            "height": 512,
            "format": "PNG",
            "sha256": digest,
            "bytes": image_path.stat().st_size,
        },
        "usage": {"generated_images": 1},
        "elapsed_seconds": 0.0,
    }
    metadata_path = image_path.with_suffix(".json")
    metadata_path.write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return image_path, metadata_path


def _write_all_synthetic_references(root: Path) -> None:
    for index in range(len(AI_CATALOG)):
        _write_synthetic_reference(root, index)


class AICatalogTests(unittest.TestCase):
    def test_catalog_structure_and_size_coverage(self) -> None:
        validate_ai_catalog()
        self.assertEqual(len(AI_CATALOG), 15)
        reference_counts = Counter(reference.category for reference in AI_CATALOG)
        self.assertEqual(
            reference_counts,
            {"weapons": 5, "equipment": 5, "items": 5},
        )
        variants = [
            variant
            for reference in AI_CATALOG
            for variant in reference.variants()
        ]
        self.assertEqual(len(variants), 30)
        variant_counts = Counter(reference.category for reference in AI_CATALOG for _ in reference.variants())
        self.assertEqual(variant_counts, {"weapons": 10, "equipment": 10, "items": 10})
        self.assertEqual(
            {variant.final_size for variant in variants},
            {16, 32, 40, 48, 64},
        )
        for reference in AI_CATALOG:
            self.assertLessEqual(len(reference.prompt), 300)
            self.assertIn("纯透明背景", reference.prompt)
            self.assertIn("无水印", reference.prompt)

    def test_existing_references_are_reused_without_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_all_synthetic_references(root)
            with patch.dict(os.environ, {}, clear=True):
                artifacts = generate_references(root, workers=1)
            self.assertEqual(len(artifacts), 15)
            self.assertTrue(all(not artifact.generated for artifact in artifacts))

    def test_unknown_only_id_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            with self.assertRaises(ValueError):
                generate_references(Path(temp_dir), only={"not_exists"})


class ArkClientPayloadTests(unittest.TestCase):
    def test_seedream_payload_matches_transparent_pixel_workflow(self) -> None:
        client = ArkImageClient(api_key="test-only-key")
        payload = client.build_payload(
            "单件像素物品图标，" + "细节" * 20,
            size="2K",
            response_format="url",
            output_format="png",
            background="transparent",
            watermark=False,
        )
        self.assertEqual(payload["model"], "doubao-seedream-5-5-261028")
        self.assertEqual(payload["size"], "2K")
        self.assertEqual(payload["response_format"], "url")
        self.assertEqual(payload["output_format"], "png")
        self.assertEqual(payload["background"], "transparent")
        self.assertFalse(payload["stream"])
        self.assertFalse(payload["watermark"])

    def test_prompt_limit_and_parameter_validation(self) -> None:
        client = ArkImageClient(api_key="test-only-key")
        with self.assertRaises(ValueError):
            client.build_payload("字" * 301)
        with self.assertRaises(ValueError):
            client.build_payload(
                "测试",
                response_format="invalid",
            )
        with self.assertRaises(ValueError):
            client.build_payload(
                "测试",
                output_format="jpeg",
                background="transparent",
            )
        with patch.dict(os.environ, {}, clear=True), self.assertRaises(RuntimeError):
            ArkImageClient()

    def test_image_download_does_not_reuse_authorized_session(self) -> None:
        client = ArkImageClient(api_key="test-only-key")
        response = Mock()
        response.content = b"png-bytes"
        response.raise_for_status.return_value = None
        with (
            patch("pixel_forge.ark_client.requests.get", return_value=response) as plain_get,
            patch.object(client._session, "get") as authorized_get,
        ):
            data = client._download_url("https://storage.example/reference.png")
        self.assertEqual(data, b"png-bytes")
        plain_get.assert_called_once_with(
            "https://storage.example/reference.png",
            timeout=client.timeout_seconds,
        )
        authorized_get.assert_not_called()


class AIProcessingAndPackTests(unittest.TestCase):
    def test_single_reference_pixel_processing_contract(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path, _ = _write_synthetic_reference(Path(temp_dir), 0)
            reference = AI_CATALOG[0]
            classic, deluxe = reference.variants()
            classic_image, _ = pixelate_reference(image_path, reference, classic)
            deluxe_image, _ = pixelate_reference(image_path, reference, deluxe)
            self.assertEqual(classic_image.size, (48, 48))
            self.assertEqual(deluxe_image.size, (64, 64))
            for image, variant in ((classic_image, classic), (deluxe_image, deluxe)):
                self.assertEqual(image.mode, "RGBA")
                alpha = set(image.getchannel("A").getdata())
                self.assertEqual(alpha, {0, 255})
                self.assertIsNotNone(image.getbbox())
                self.assertGreater(image.getbbox()[0], 0)
                self.assertGreater(image.getbbox()[1], 0)
                self.assertLess(image.getbbox()[2], image.width)
                self.assertLess(image.getbbox()[3], image.height)
                scale = variant.pixel_scale
                pixels = image.load()
                for y in range(0, image.height, scale):
                    for x in range(0, image.width, scale):
                        expected = pixels[x, y]
                        for dy in range(scale):
                            for dx in range(scale):
                                self.assertEqual(pixels[x + dx, y + dy], expected)

    def test_full_ai_pack_build_verify_and_tamper_detection(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs_dir = base / "refs"
            out_dir = base / "pack"
            _write_all_synthetic_references(refs_dir)
            manifest = build_ai_pack(refs_dir, out_dir, force=True)
            self.assertEqual(manifest["schema_version"], 2)
            self.assertEqual(manifest["totals"]["assets"], 30)
            self.assertEqual(manifest["totals"]["references"], 15)
            self.assertEqual(
                manifest["totals"]["by_category"],
                {"weapons": 10, "equipment": 10, "items": 10},
            )
            self.assertEqual(
                len(list((out_dir / "sprites").rglob("*.png"))),
                30,
            )
            self.assertTrue((out_dir / "references" / "contact-sheet.png").is_file())
            self.assertTrue((out_dir / "catalog.html").is_file())
            result = verify_pack(out_dir)
            self.assertTrue(result.ok, msg="\n".join(result.errors))

            manifest_text = (out_dir / "manifest.json").read_text(encoding="utf-8")
            html_text = (out_dir / "catalog.html").read_text(encoding="utf-8")
            self.assertNotIn("Bearer ", manifest_text)
            self.assertNotIn("ARK_API_KEY", manifest_text)
            self.assertNotIn("test-only-key", manifest_text + html_text)
            self.assertIn("doubao-seedream-5-5-261028", manifest_text)
            self.assertEqual(len(manifest["source"]["references"]), 15)
            for asset in manifest["assets"]:
                self.assertIn("source", asset)
                self.assertEqual(
                    asset["source"]["model"],
                    "doubao-seedream-5-5-261028",
                )
                self.assertLessEqual(
                    asset["palette_count"],
                    asset["processing"]["palette_colors_target"] + 3,
                )

            real_reference = (
                out_dir
                / manifest["source"]["references"][0]["file"]
            )
            raw = bytearray(real_reference.read_bytes())
            raw[-1] ^= 0x01
            real_reference.write_bytes(bytes(raw))
            tampered = verify_pack(out_dir)
            self.assertFalse(tampered.ok)
            self.assertTrue(any("模型参考图 SHA-256" in error for error in tampered.errors))


if __name__ == "__main__":
    unittest.main()

