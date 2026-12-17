"""Pixel Forge 核心生成与校验流程测试。"""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from pixel_forge.catalog import CATALOG, CATEGORY_LABELS
from pixel_forge.generator import (
    MAX_SIZE,
    MIN_SIZE,
    build_pack,
    inspect_image,
    render_asset,
    validate_catalog,
    validate_template_library,
    verify_pack,
)


class TemplateAndCatalogTests(unittest.TestCase):
    def test_template_library_is_valid(self) -> None:
        validate_template_library()

    def test_catalog_has_expected_coverage(self) -> None:
        validate_catalog()
        self.assertEqual(len(CATALOG), 72)
        counts = {category: 0 for category in CATEGORY_LABELS}
        for spec in CATALOG:
            counts[spec.category] += 1
        self.assertEqual(counts, {"weapons": 24, "equipment": 24, "items": 24})
        self.assertEqual(len({spec.id for spec in CATALOG}), len(CATALOG))

    def test_render_all_assets_obey_pixel_contract(self) -> None:
        pixel_payloads: set[bytes] = set()
        widths: set[int] = set()
        heights: set[int] = set()
        for spec in CATALOG:
            with self.subTest(asset=spec.id):
                rendered = render_asset(spec)
                image = rendered.image
                info = inspect_image(image)
                self.assertEqual(image.mode, "RGBA")
                self.assertGreaterEqual(image.width, MIN_SIZE)
                self.assertLessEqual(image.width, MAX_SIZE)
                self.assertGreaterEqual(image.height, MIN_SIZE)
                self.assertLessEqual(image.height, MAX_SIZE)
                self.assertEqual(info["alpha_values"], [0, 255])
                self.assertIsNotNone(info["bbox"])
                widths.add(image.width)
                heights.add(image.height)
                pixel_payloads.add(image.tobytes())

                # 整数倍缩放后的每个逻辑像素必须形成完全一致的色块。
                scale = spec.scale
                pixels = image.load()
                for ly in range(rendered.logical_height):
                    for lx in range(rendered.logical_width):
                        expected = pixels[lx * scale, ly * scale]
                        for dy in range(scale):
                            for dx in range(scale):
                                self.assertEqual(
                                    pixels[lx * scale + dx, ly * scale + dy],
                                    expected,
                                )

        self.assertIn(16, widths)
        self.assertIn(16, heights)
        self.assertIn(64, widths)
        self.assertIn(64, heights)
        self.assertEqual(len(pixel_payloads), len(CATALOG))

    def test_render_is_deterministic(self) -> None:
        spec = CATALOG[1]
        first = render_asset(spec).image.tobytes()
        second = render_asset(spec).image.tobytes()
        self.assertEqual(first, second)


class PackBuildTests(unittest.TestCase):
    def test_build_and_verify_full_pack(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "pack"
            manifest = build_pack(output)
            result = verify_pack(output)
            self.assertTrue(result.ok, msg="\n".join(result.errors))
            self.assertEqual(result.asset_count, 72)
            self.assertEqual(manifest["totals"]["assets"], 72)
            self.assertEqual(
                manifest["totals"]["by_category"],
                {"weapons": 24, "equipment": 24, "items": 24},
            )
            self.assertTrue((output / "manifest.json").is_file())
            self.assertTrue((output / "contact-sheet.png").is_file())
            self.assertTrue((output / "catalog.html").is_file())
            self.assertTrue((output / "sheets" / "all.png").is_file())
            sizes = {asset["size"] for asset in manifest["assets"]}
            self.assertIn("16x16", sizes)
            self.assertIn("16x20", sizes)
            self.assertIn("16x24", sizes)
            self.assertIn("64x64", sizes)
            html = (output / "catalog.html").read_text(encoding="utf-8")
            self.assertIn("PIXEL FORGE", html)
            self.assertNotIn("__PAYLOAD__", html)
            on_disk = json.loads(
                (output / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(on_disk["generator"]["version"], manifest["generator"]["version"])

    def test_existing_directory_requires_force(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "pack"
            build_pack(output)
            marker = output / "old-marker.txt"
            marker.write_text("旧内容", encoding="utf-8")
            with self.assertRaises(FileExistsError):
                build_pack(output)
            build_pack(output, force=True)
            self.assertFalse(marker.exists())
            self.assertTrue(verify_pack(output).ok)

    def test_verify_detects_tampered_sprite(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "pack"
            build_pack(output)
            target = output / "sprites" / "weapons" / "sword_iron.png"
            target.write_bytes(b"not-a-valid-png")
            result = verify_pack(output)
            self.assertFalse(result.ok)
            self.assertTrue(any("SHA-256" in error for error in result.errors))

    def test_verify_detects_extra_sprite_file(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "pack"
            build_pack(output)
            source = output / "sprites" / "items" / "apple_crimson.png"
            shutil.copyfile(source, output / "sprites" / "items" / "unexpected.png")
            result = verify_pack(output)
            self.assertFalse(result.ok)
            self.assertTrue(any("多余素材" in error for error in result.errors))

    def test_sprite_sheet_contains_all_cells(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output = Path(temp_dir) / "pack"
            manifest = build_pack(output)
            sheet_path = output / manifest["sheets"]["all"]["file"]
            with Image.open(sheet_path) as sheet:
                self.assertEqual(sheet.mode, "RGBA")
                self.assertEqual(
                    sheet.size,
                    (
                        manifest["sheets"]["all"]["columns"]
                        * manifest["sheets"]["all"]["cell_size"],
                        manifest["sheets"]["all"]["rows"]
                        * manifest["sheets"]["all"]["cell_size"],
                    ),
                )
                self.assertEqual(len(manifest["sheets"]["all"]["order"]), 72)
                cell_size = manifest["sheets"]["all"]["cell_size"]
                columns = manifest["sheets"]["all"]["columns"]
                for index in range(72):
                    column = index % columns
                    row = index // columns
                    cell = sheet.crop(
                        (
                            column * cell_size,
                            row * cell_size,
                            (column + 1) * cell_size,
                            (row + 1) * cell_size,
                        )
                    )
                    self.assertIsNotNone(cell.getbbox(), msg=f"图集第 {index} 格为空")


if __name__ == "__main__":
    unittest.main()

