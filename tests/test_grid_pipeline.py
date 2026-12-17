"""3×3 九宫格裁切、背景移除与 16×16 至 64×64 素材包测试。"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image, ImageDraw

from pixel_forge.generator import verify_pack
from pixel_forge.grid_catalog import (
    DEFAULT_FINAL_SIZE,
    GRID_CELL_COUNT,
    GRID_SHEETS,
    validate_grid_catalog,
)
from pixel_forge.grid_plan import PLAN_SCHEMA_VERSION, load_grid_plan
from pixel_forge.grid_pipeline import (
    build_grid_pack,
    generate_grid_references,
    grid_reference_path,
)
from pixel_forge.grid_processor import (
    _border_connected_foreground,
    grid_cell_box,
    process_grid_item,
)


def _write_grid_reference(root: Path, sheet_index: int, *, opaque_white: bool) -> tuple[Path, Path]:
    return _write_grid_reference_for_sheet(
        root,
        GRID_SHEETS[sheet_index],
        opaque_white=opaque_white,
    )


def _write_grid_reference_for_sheet(
    root: Path,
    sheet,
    *,
    opaque_white: bool,
) -> tuple[Path, Path]:
    image_path = grid_reference_path(root, sheet)
    image_path.parent.mkdir(parents=True, exist_ok=True)
    size = 384
    cell = size // 3
    background = (252, 252, 250, 255) if opaque_white else (0, 0, 0, 0)
    canvas = Image.new("RGBA", (size, size), background)
    draw = ImageDraw.Draw(canvas)
    for index in range(GRID_CELL_COUNT):
        column = index % 3
        row = index // 3
        cx = column * cell + cell // 2
        cy = row * cell + cell // 2
        radius = 34 if index % 2 == 0 else 28
        dark = (25, 22 + index * 3 % 24, 34, 255)
        base = (70 + index * 17 % 130, 90 + index * 13 % 120, 180 - index * 9 % 90, 255)
        accent = (238 - index * 7 % 90, 120 + index * 11 % 90, 85 + index * 5 % 120, 255)
        outer = [
            (cx, cy - radius - 5),
            (cx + radius + 5, cy),
            (cx, cy + radius + 5),
            (cx - radius - 5, cy),
        ]
        inner = [
            (cx, cy - radius),
            (cx + radius, cy),
            (cx, cy + radius),
            (cx - radius, cy),
        ]
        draw.polygon(outer, fill=dark)
        draw.polygon(inner, fill=base)
        draw.rectangle((cx - 8, cy - 8, cx + 8, cy + 8), fill=(255, 255, 255, 255) if opaque_white else accent)
    canvas.save(image_path, format="PNG", optimize=True)
    digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
    metadata = {
        "provider": "volcengine-ark",
        "adapter": "openai_images",
        "endpoint": "https://example.invalid/api/v3/images/generations",
        "model": "doubao-seedream-5-5-261028",
        "prompt": sheet.prompt,
        "request": {
            "size": "1K",
            "response_format": "url",
            "output_format": "png",
            "background": "transparent",
            "stream": False,
            "watermark": False,
        },
        "image": {
            "file": image_path.name,
            "width": size,
            "height": size,
            "format": "PNG",
            "sha256": digest,
            "bytes": image_path.stat().st_size,
        },
        "usage": {"generated_images": 1},
        "elapsed_seconds": 0.0,
    }
    metadata_path = image_path.with_suffix(".json")
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return image_path, metadata_path


def _write_all_grids(root: Path) -> None:
    _write_grid_reference(root, 0, opaque_white=True)
    _write_grid_reference(root, 1, opaque_white=False)


def _write_plan(path: Path, sheet) -> None:
    payload = {
        "schema_version": PLAN_SCHEMA_VERSION,
        "sheets": [
            {
                "id": sheet.id,
                "name": sheet.name,
                "english_name": sheet.english_name,
                "description": sheet.description,
                "prompt": sheet.prompt,
                "outline_hex": sheet.outline_hex,
                "palette_colors": sheet.palette_colors,
                "margin_ratio": sheet.margin_ratio,
                "add_outline": sheet.add_outline,
                "final_size": sheet.final_size,
                "items": [
                    {
                        "id": item.id,
                        "name": item.name,
                        "english_name": item.english_name,
                        "category": item.category,
                        "archetype": item.archetype,
                        "subject": item.subject,
                        "tags": list(item.tags),
                        "cell_index": item.cell_index,
                    }
                    for item in sheet.items
                ],
            }
        ],
    }
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


class _FakeImageClient:
    providers_seen: list[str] = []

    def __init__(self, provider) -> None:
        self.provider = provider
        self.providers_seen.append(provider.name)

    def generate(self, prompt: str, destination: Path, *, size: str = "1K") -> None:
        image = Image.new("RGBA", (384, 384), (0, 0, 0, 0))
        draw = ImageDraw.Draw(image)
        for index in range(9):
            column = index % 3
            row = index // 3
            cx = column * 128 + 64
            cy = row * 128 + 64
            draw.rectangle((cx - 24, cy - 24, cx + 24, cy + 24), fill=(80, 120, 200, 255))
        image.save(destination, format="PNG")
        image_meta = {
            "file": destination.name,
            "width": 384,
            "height": 384,
            "format": "PNG",
            "sha256": hashlib.sha256(destination.read_bytes()).hexdigest(),
            "bytes": destination.stat().st_size,
        }
        metadata = {
            "provider": self.provider.name,
            "adapter": self.provider.type,
            "endpoint": self.provider.endpoint,
            "model": self.provider.model,
            "prompt": prompt,
            "request": {"size": size},
            "image": image_meta,
            "usage": {},
            "elapsed_seconds": 0.0,
        }
        destination.with_suffix(".json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )


class GridCatalogTests(unittest.TestCase):
    def test_two_sheets_cover_eighteen_balanced_items(self) -> None:
        validate_grid_catalog()
        self.assertEqual(len(GRID_SHEETS), 2)
        all_items = [item for sheet in GRID_SHEETS for item in sheet.items]
        self.assertEqual(len(all_items), 18)
        counts = {"weapons": 0, "equipment": 0, "items": 0}
        for item in all_items:
            counts[item.category] += 1
        self.assertEqual(counts, {"weapons": 6, "equipment": 6, "items": 6})
        self.assertEqual(len({item.id for item in all_items}), 18)
        for sheet in GRID_SHEETS:
            self.assertEqual(len(sheet.items), 9)
            self.assertEqual([item.cell_index for item in sheet.items], list(range(9)))
            self.assertLessEqual(len(sheet.prompt), 300)
            self.assertIn("3列×3行", sheet.prompt)
            self.assertIn("16×16像素", sheet.prompt)

    def test_cell_boundaries_cover_image_without_overlap(self) -> None:
        boxes = [grid_cell_box(1024, 1024, index) for index in range(9)]
        self.assertEqual(boxes[0], (0, 0, 341, 341))
        self.assertEqual(boxes[2], (683, 0, 1024, 341))
        self.assertEqual(boxes[6], (0, 683, 341, 1024))
        self.assertEqual(boxes[8], (683, 683, 1024, 1024))
        self.assertEqual(sum((box[2] - box[0]) * (box[3] - box[1]) for box in boxes), 1024 * 1024)
        with self.assertRaises(ValueError):
            grid_cell_box(1024, 1024, 9)

    def test_existing_grids_are_reused_without_api_key(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _write_all_grids(root)
            with patch.dict(os.environ, {}, clear=True):
                artifacts = generate_grid_references(root, workers=2)
            self.assertEqual(len(artifacts), 2)
            self.assertTrue(all(not artifact.generated for artifact in artifacts))
            self.assertEqual(artifacts[0].background_mode, "border-key")
            self.assertEqual(artifacts[1].background_mode, "alpha")

    def test_reused_sheet_id_rejects_a_changed_prompt(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            sheet = GRID_SHEETS[0]
            _write_grid_reference_for_sheet(root, sheet, opaque_white=False)
            changed = replace(
                sheet,
                prompt=sheet.prompt.replace("第一行", "新版第一行"),
            )
            with self.assertRaisesRegex(ValueError, "提示词与当前计划不一致"):
                generate_grid_references(
                    root,
                    sheets=(changed,),
                    workers=1,
                )

    def test_generation_uses_selected_non_ark_provider(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            config_path = base / "config.json"
            config_path.write_text(
                json.dumps(
                    {
                        "schema_version": 1,
                        "default_provider": "openai",
                        "providers": {
                            "openai": {
                                "api_key_env": "OPENAI_API_KEY",
                                "model": "gpt-image-1",
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            _FakeImageClient.providers_seen = []
            with (
                patch.dict(os.environ, {"OPENAI_API_KEY": "unit-test-key"}, clear=True),
                patch(
                    "pixel_forge.model_config.default_user_config_path",
                    return_value=base / "no-global-config.json",
                ),
                patch(
                    "pixel_forge.grid_pipeline.ImageGenerationClient",
                    _FakeImageClient,
                ),
            ):
                artifacts = generate_grid_references(
                    base / "refs",
                    sheets=(GRID_SHEETS[0],),
                    config_path=config_path,
                    workers=1,
                )
            self.assertEqual(len(artifacts), 1)
            self.assertTrue(artifacts[0].generated)
            self.assertEqual(artifacts[0].metadata["provider"], "openai")
            self.assertEqual(artifacts[0].metadata["model"], "gpt-image-1")
            self.assertTrue(all(name == "openai" for name in _FakeImageClient.providers_seen))

    def test_project_plan_loads_and_builds_without_plugin_edits(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs = base / "refs"
            out = base / "pack"
            plan_path = base / "grid-plan.json"
            _write_grid_reference(refs, 0, opaque_white=True)
            _write_plan(plan_path, GRID_SHEETS[0])
            sheets = load_grid_plan(plan_path)
            self.assertEqual(len(sheets), 1)
            self.assertEqual(sheets[0].id, "arcane_workshop")
            self.assertEqual(len(sheets[0].items), 9)
            manifest = build_grid_pack(refs, out, sheets=sheets, force=True)
            self.assertEqual(manifest["totals"]["assets"], 9)
            self.assertEqual(manifest["totals"]["references"], 1)
            self.assertEqual(
                manifest["totals"]["by_category"],
                {"weapons": 3, "equipment": 3, "items": 3},
            )
            result = verify_pack(out)
            self.assertTrue(result.ok, msg="\n".join(result.errors))

    def test_64px_plan_builds_64px_assets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs = base / "refs"
            out = base / "pack"
            plan_path = base / "grid-plan-64.json"
            sheet64 = replace(
                GRID_SHEETS[0],
                id="arcane_workshop_64",
                name="奥术工坊 64 像素九宫格",
                prompt=GRID_SHEETS[0].prompt.replace("16×16像素", "64×64像素"),
                final_size=64,
                palette_colors=20,
            )
            _write_grid_reference_for_sheet(refs, sheet64, opaque_white=True)
            _write_plan(plan_path, sheet64)
            sheets = load_grid_plan(plan_path)
            self.assertEqual(sheets[0].final_size, 64)
            manifest = build_grid_pack(refs, out, sheets=sheets, force=True)
            self.assertEqual(manifest["totals"]["assets"], 9)
            self.assertEqual(
                manifest["source"]["grid_layout"]["final_sizes"],
                [64],
            )
            self.assertTrue(all(asset["size"] == "64x64" for asset in manifest["assets"]))
            for asset in manifest["assets"]:
                with Image.open(out / asset["file"]) as image:
                    self.assertEqual(image.size, (64, 64))
            result = verify_pack(out)
            self.assertTrue(result.ok, msg="\n".join(result.errors))


class GridProcessorTests(unittest.TestCase):
    def test_border_key_preserves_enclosed_white_highlight(self) -> None:
        cell = np.full((80, 80, 4), 255, dtype=np.uint8)
        cell[20:60, 20:60] = (20, 20, 24, 255)
        cell[30:50, 30:50] = (255, 255, 255, 255)
        foreground = _border_connected_foreground(cell, color_threshold=34.0)
        self.assertFalse(foreground[0, 0])
        self.assertTrue(foreground[20, 20])
        self.assertTrue(foreground[40, 40])
        self.assertFalse(foreground[15, 40])

    def test_single_grid_cell_produces_crisp_16px_asset(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path, _ = _write_grid_reference(Path(temp_dir), 0, opaque_white=True)
            sheet = GRID_SHEETS[0]
            processed = process_grid_item(image_path, sheet, sheet.items[0])
            self.assertEqual(
                processed.image.size,
                (DEFAULT_FINAL_SIZE, DEFAULT_FINAL_SIZE),
            )
            self.assertEqual(processed.image.mode, "RGBA")
            self.assertEqual(set(processed.image.getchannel("A").getdata()), {0, 255})
            self.assertEqual(processed.background_mode, "border-key")
            self.assertEqual(processed.cell_row, 0)
            self.assertEqual(processed.cell_column, 0)
            self.assertIsNotNone(processed.image.getbbox())


class GridPackTests(unittest.TestCase):
    def test_full_grid_pack_build_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs = base / "refs"
            out = base / "pack"
            _write_all_grids(refs)
            manifest = build_grid_pack(refs, out, force=True)
            self.assertEqual(manifest["schema_version"], 3)
            self.assertEqual(manifest["totals"]["assets"], 18)
            self.assertEqual(manifest["totals"]["references"], 2)
            self.assertEqual(
                manifest["totals"]["by_category"],
                {"weapons": 6, "equipment": 6, "items": 6},
            )
            self.assertEqual(len(list((out / "sprites").rglob("*.png"))), 18)
            self.assertTrue((out / "references" / "contact-sheet.png").is_file())
            self.assertTrue((out / "catalog.html").is_file())
            result = verify_pack(out)
            self.assertTrue(result.ok, msg="\n".join(result.errors))

            assets = manifest["assets"]
            self.assertTrue(all(asset["size"] == "16x16" for asset in assets))
            modes = {
                asset["grid"]["sheet_id"]: asset["processing"]["background_mode"]
                for asset in assets
            }
            self.assertEqual(
                modes,
                {"arcane_workshop": "border-key", "mystic_vault": "alpha"},
            )
            text = (out / "manifest.json").read_text(encoding="utf-8")
            html = (out / "catalog.html").read_text(encoding="utf-8")
            self.assertNotIn("Bearer ", text)
            self.assertNotIn("ARK_API_KEY", text + html)
            self.assertEqual(len(manifest["source"]["references"]), 2)
            self.assertEqual(
                manifest["source"]["grid_layout"]["reference_calls"],
                2,
            )
            self.assertEqual(
                manifest["source"]["grid_layout"]["items"],
                18,
            )

            reference = out / manifest["source"]["references"][0]["file"]
            raw = bytearray(reference.read_bytes())
            raw[-1] ^= 0x01
            reference.write_bytes(bytes(raw))
            tampered = verify_pack(out)
            self.assertFalse(tampered.ok)
            self.assertTrue(any("模型参考图 SHA-256" in error for error in tampered.errors))

    def test_multiple_plans_accumulate_into_one_library_and_catalog(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs = base / "refs"
            out = base / "library"
            sheet_first = replace(
                GRID_SHEETS[0],
                id="project_library_first",
                name="项目统一素材库 A",
            )
            sheet_second = replace(
                GRID_SHEETS[1],
                id="project_library_second",
                name="项目统一素材库 B",
                prompt=GRID_SHEETS[1].prompt.replace("16×16像素", "32×32像素"),
                final_size=32,
            )
            _write_grid_reference_for_sheet(refs, sheet_first, opaque_white=True)
            _write_grid_reference_for_sheet(refs, sheet_second, opaque_white=False)

            first = build_grid_pack(refs, out, sheets=(sheet_first,))
            self.assertEqual(first["totals"]["assets"], 9)

            # 第二次不传 reset/force，也不换目录：应自动增量合并。
            second = build_grid_pack(refs, out, sheets=(sheet_second,))
            self.assertEqual(second["totals"]["assets"], 18)
            self.assertEqual(second["totals"]["references"], 2)
            self.assertEqual(
                second["totals"]["by_category"],
                {"weapons": 6, "equipment": 6, "items": 6},
            )
            self.assertEqual(
                [record["id"] for record in second["source"]["references"]],
                ["project_library_first", "project_library_second"],
            )
            self.assertEqual(
                second["source"]["grid_layout"]["final_sizes"],
                [16, 32],
            )
            self.assertEqual(len(list((out / "sprites").rglob("*.png"))), 18)
            html = (out / "catalog.html").read_text(encoding="utf-8")
            self.assertIn("project_library_first", html)
            self.assertIn("project_library_second", html)
            result = verify_pack(out)
            self.assertTrue(result.ok, msg="\n".join(result.errors))

    def test_rebuilding_one_sheet_replaces_only_its_nine_assets(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs = base / "refs"
            out = base / "library"
            sheet_first = replace(
                GRID_SHEETS[0],
                id="replaceable_sheet",
                name="可重建九宫格",
            )
            sheet_second = replace(
                GRID_SHEETS[1],
                id="preserved_sheet",
                name="保留九宫格",
            )
            _write_grid_reference_for_sheet(refs, sheet_first, opaque_white=True)
            _write_grid_reference_for_sheet(refs, sheet_second, opaque_white=False)
            build_grid_pack(refs, out, sheets=(sheet_first,))
            build_grid_pack(refs, out, sheets=(sheet_second,))

            old_first_item = sheet_first.items[0]
            replacement_item = replace(
                old_first_item,
                id="replaceable_sheet_new_item",
                name="重建后的新物品",
                english_name="Rebuilt First Item",
            )
            rebuilt_first = replace(
                sheet_first,
                items=(replacement_item, *sheet_first.items[1:]),
            )
            manifest = build_grid_pack(refs, out, sheets=(rebuilt_first,))
            ids = {asset["id"] for asset in manifest["assets"]}
            self.assertEqual(manifest["totals"]["assets"], 18)
            self.assertIn("replaceable_sheet_new_item", ids)
            self.assertIn(sheet_second.items[0].id, ids)
            self.assertNotIn(old_first_item.id, ids)
            self.assertEqual(
                [record["id"] for record in manifest["source"]["references"]],
                ["replaceable_sheet", "preserved_sheet"],
            )
            self.assertFalse(
                (out / "sprites" / old_first_item.category / f"{old_first_item.id}.png").exists()
            )
            result = verify_pack(out)
            self.assertTrue(result.ok, msg="\n".join(result.errors))

    def test_reset_rebuilds_library_with_only_selected_plan(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs = base / "refs"
            out = base / "library"
            sheet_first = replace(GRID_SHEETS[0], id="reset_first")
            sheet_second = replace(GRID_SHEETS[1], id="reset_second")
            _write_grid_reference_for_sheet(refs, sheet_first, opaque_white=True)
            _write_grid_reference_for_sheet(refs, sheet_second, opaque_white=False)
            build_grid_pack(refs, out, sheets=(sheet_first,))
            manifest = build_grid_pack(
                refs,
                out,
                sheets=(sheet_second,),
                reset=True,
            )
            self.assertEqual(manifest["totals"]["assets"], 9)
            self.assertEqual(manifest["totals"]["references"], 1)
            self.assertEqual(
                [record["id"] for record in manifest["source"]["references"]],
                ["reset_second"],
            )
            result = verify_pack(out)
            self.assertTrue(result.ok, msg="\n".join(result.errors))

    def test_cross_sheet_item_id_collision_preserves_existing_library(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs = base / "refs"
            out = base / "library"
            sheet_first = replace(GRID_SHEETS[0], id="collision_first")
            sheet_collision = replace(
                GRID_SHEETS[1],
                id="collision_second",
                items=GRID_SHEETS[0].items,
            )
            _write_grid_reference_for_sheet(refs, sheet_first, opaque_white=True)
            _write_grid_reference_for_sheet(refs, sheet_collision, opaque_white=False)
            build_grid_pack(refs, out, sheets=(sheet_first,))
            before = (out / "manifest.json").read_bytes()
            with self.assertRaisesRegex(ValueError, "重复素材 ID"):
                build_grid_pack(refs, out, sheets=(sheet_collision,))
            self.assertEqual((out / "manifest.json").read_bytes(), before)
            result = verify_pack(out)
            self.assertTrue(result.ok, msg="\n".join(result.errors))


if __name__ == "__main__":
    unittest.main()

