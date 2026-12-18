"""插件清单、技能入口和独立脚本执行测试。"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from PIL import Image, ImageDraw

from pixel_forge.grid_plan import load_grid_plan

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
WRAPPER = PLUGIN_ROOT / "skills" / "pixel-asset-forge" / "scripts" / "pixel_assets.py"
EXAMPLE_PLAN = PLUGIN_ROOT / "examples" / "grid-plan.example.json"


def _create_synthetic_grid(plan_path: Path, refs_dir: Path) -> None:
    sheets = load_grid_plan(plan_path)
    sheet = sheets[0]
    refs_dir.mkdir(parents=True, exist_ok=True)
    size = 384
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    for index in range(sheet.cell_count):
        row, column = sheet.position(index)
        left = round(column * size / sheet.columns)
        right = round((column + 1) * size / sheet.columns)
        top = round(row * size / sheet.rows)
        bottom = round((row + 1) * size / sheet.rows)
        cx = (left + right) // 2
        cy = (top + bottom) // 2
        radius = max(10, min(right - left, bottom - top) // 5)
        color = (80 + index * 15, 110 + index * 7 % 100, 210 - index * 9, 255)
        points = [
            (cx, cy - radius),
            (cx + radius, cy),
            (cx, cy + radius),
            (cx - radius, cy),
        ]
        draw.polygon(points, fill=(24, 22, 34, 255))
        inner = max(5, radius * 2 // 3)
        draw.ellipse((cx - inner, cy - inner, cx + inner, cy + inner), fill=color)
        center = max(2, inner // 5)
        draw.rectangle(
            (cx - center, cy - center, cx + center, cy + center),
            fill=(246, 220, 120, 255),
        )
    image_path = refs_dir / f"{sheet.id}.png"
    canvas.save(image_path, format="PNG", optimize=True)
    digest = hashlib.sha256(image_path.read_bytes()).hexdigest()
    metadata = {
        "provider": "volcengine-ark",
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
    image_path.with_suffix(".json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _write_single_sheet_plan(path: Path, sheet) -> None:
    payload = {
        "schema_version": 1,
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
                "logical_size": sheet.logical_size,
                "columns": sheet.columns,
                "rows": sheet.rows,
                "content_mode": sheet.content_mode,
                "style_preset": sheet.style_preset,
                "reference_size": sheet.reference_size,
                "category_labels": dict(sheet.category_labels),
                "append_prompt_suffix": sheet.append_prompt_suffix,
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
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


class PluginManifestTests(unittest.TestCase):
    def test_codex_and_marketplace_manifests_are_consistent(self) -> None:
        codex_manifest = json.loads(
            (PLUGIN_ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
        )
        root_manifest = json.loads(
            (PLUGIN_ROOT / "plugin.json").read_text(encoding="utf-8")
        )
        marketplace = json.loads(
            (PLUGIN_ROOT / ".agents" / "plugins" / "marketplace.json").read_text(
                encoding="utf-8"
            )
        )
        self.assertEqual(codex_manifest["name"], "pixel-forge")
        self.assertEqual(root_manifest["name"], "pixel-forge")
        self.assertNotIn("Minecraft-style", codex_manifest["description"])
        self.assertIn("1×1–6×6", codex_manifest["description"])
        self.assertEqual(codex_manifest["version"], root_manifest["version"])
        self.assertEqual(marketplace["name"], "pixel-forge")
        self.assertEqual(codex_manifest["skills"], "./skills/")
        entry = marketplace["plugins"][0]
        self.assertEqual(entry["name"], "pixel-forge")
        self.assertEqual(entry["version"], codex_manifest["version"])
        self.assertEqual(entry["source"], {"source": "local", "path": "./"})
        for key in ("composerIcon", "logo"):
            asset = PLUGIN_ROOT / codex_manifest["interface"][key]
            self.assertTrue(asset.is_file(), msg=str(asset))
        for screenshot in codex_manifest["interface"]["screenshots"]:
            self.assertTrue((PLUGIN_ROOT / screenshot).is_file())

    def test_skill_entry_files_and_openai_metadata_exist(self) -> None:
        skill_dir = PLUGIN_ROOT / "skills" / "pixel-asset-forge"
        skill_text = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
        self.assertTrue(skill_text.startswith("---\nname: pixel-asset-forge\n"))
        self.assertIn("grid-build", skill_text)
        self.assertIn("grid-process", skill_text)
        self.assertIn("API Key", skill_text)
        self.assertIn("1×1", skill_text)
        self.assertIn("6×6", skill_text)
        self.assertIn("content_mode", skill_text)
        self.assertIn("prompt-patterns.md", skill_text)
        self.assertIn("style-presets.md", skill_text)
        self.assertIn("layout-check", skill_text)
        self.assertIn("recommend-grid", skill_text)
        metadata = (skill_dir / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn('display_name: "Pixel Asset Forge"', metadata)
        self.assertIn("$pixel-asset-forge", metadata)
        self.assertTrue((skill_dir / "scripts" / "pixel_assets.py").is_file())
        self.assertTrue((skill_dir / "references" / "workflow.md").is_file())
        self.assertTrue((skill_dir / "references" / "prompt-patterns.md").is_file())
        self.assertTrue((skill_dir / "references" / "style-presets.md").is_file())
        workflow_text = (skill_dir / "references" / "workflow.md").read_text(encoding="utf-8")
        self.assertIn("category_labels", workflow_text)
        self.assertIn("logical_size", workflow_text)

    def test_example_plan_is_valid_and_covers_all_categories(self) -> None:
        sheets = load_grid_plan(EXAMPLE_PLAN)
        self.assertEqual(len(sheets), 1)
        self.assertEqual(len(sheets[0].items), 9)
        self.assertEqual(sheets[0].final_size, 64)
        counts = {"weapons": 0, "equipment": 0, "items": 0}
        for item in sheets[0].items:
            counts[item.category] += 1
        self.assertEqual(counts, {"weapons": 3, "equipment": 3, "items": 3})
        self.assertLessEqual(len(sheets[0].prompt), 300)

    def test_example_plans_cover_sprite_scene_and_tile_modes(self) -> None:
        examples = PLUGIN_ROOT / "examples"
        sprite = load_grid_plan(examples / "grid-plan.example.json")[0]
        scene = load_grid_plan(examples / "grid-plan-scene.example.json")[0]
        tiles = load_grid_plan(examples / "grid-plan-tiles.example.json")[0]
        self.assertEqual(sprite.content_mode, "sprite")
        self.assertEqual(scene.content_mode, "scene")
        self.assertEqual((scene.columns, scene.rows), (2, 2))
        self.assertEqual((scene.final_size, scene.logical_size_value), (64, 32))
        self.assertEqual(scene.style_preset, "stardew-valley")
        self.assertEqual(tiles.content_mode, "tile")
        self.assertEqual((tiles.columns, tiles.rows), (4, 4))
        self.assertEqual((tiles.final_size, tiles.logical_size_value), (32, 16))


class PluginWrapperTests(unittest.TestCase):
    def test_wrapper_help_runs_from_unrelated_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            result = subprocess.run(
                [sys.executable, str(WRAPPER), "--help"],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env={**os.environ, "PYTHONUTF8": "1"},
                check=False,
            )
        self.assertEqual(result.returncode, 0, msg=result.stderr)
        self.assertIn("grid-build", result.stdout)
        self.assertIn("status", result.stdout)
        self.assertIn("recommend-grid", result.stdout)
        self.assertIn("layout-check", result.stdout)

    def test_wrapper_processes_scene_example_and_layout_check(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            plan = PLUGIN_ROOT / "examples" / "grid-plan-scene.example.json"
            refs = base / "refs"
            out = base / "out"
            _create_synthetic_grid(plan, refs)
            env = {**os.environ, "PYTHONUTF8": "1"}
            env.pop("ARK_API_KEY", None)
            process = subprocess.run(
                [
                    sys.executable,
                    str(WRAPPER),
                    "grid-process",
                    "--plan",
                    str(plan),
                    "--refs-dir",
                    str(refs),
                    "--out",
                    str(out),
                    "--reset",
                ],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                check=False,
            )
            self.assertEqual(process.returncode, 0, msg=process.stderr)
            manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["schema_version"], 4)
            self.assertEqual(manifest["totals"]["assets"], 4)
            self.assertTrue(all(asset["processing"]["content_mode"] == "scene" for asset in manifest["assets"]))
            self.assertTrue(all(asset["alpha_values"] == [255] for asset in manifest["assets"]))
            layout = subprocess.run(
                [
                    sys.executable,
                    str(WRAPPER),
                    "layout-check",
                    "--plan",
                    str(plan),
                    "--refs-dir",
                    str(refs),
                ],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                check=False,
            )
            self.assertEqual(layout.returncode, 0, msg=layout.stdout + layout.stderr)
            self.assertIn("O O", layout.stdout)

    def test_wrapper_processes_custom_plan_offline_and_verifies(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            refs = base / "refs"
            out = base / "out"
            _create_synthetic_grid(EXAMPLE_PLAN, refs)
            env = {**os.environ, "PYTHONUTF8": "1"}
            env.pop("ARK_API_KEY", None)
            process = subprocess.run(
                [
                    sys.executable,
                    str(WRAPPER),
                    "grid-process",
                    "--plan",
                    str(EXAMPLE_PLAN),
                    "--refs-dir",
                    str(refs),
                    "--out",
                    str(out),
                    "--force",
                ],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                check=False,
            )
            self.assertEqual(process.returncode, 0, msg=process.stderr)
            self.assertEqual(len(list((out / "sprites").rglob("*.png"))), 9)
            manifest = json.loads(
                (out / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["totals"]["assets"], 9)
            self.assertEqual(manifest["totals"]["references"], 1)
            self.assertTrue(
                all(asset["size"] == "64x64" for asset in manifest["assets"])
            )
            verify = subprocess.run(
                [sys.executable, str(WRAPPER), "verify", str(out)],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                check=False,
            )
            self.assertEqual(verify.returncode, 0, msg=verify.stderr)
            self.assertIn("校验通过", verify.stdout)

    def test_wrapper_accumulates_repeated_runs_in_default_project_library(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            template = load_grid_plan(EXAMPLE_PLAN)[0]
            first_sheet = replace(
                template,
                id="wrapper_library_first",
                name="项目默认素材库 A",
            )
            second_items = tuple(
                replace(item, id=f"wrapper_second_{item.id}")
                for item in template.items
            )
            second_sheet = replace(
                template,
                id="wrapper_library_second",
                name="项目默认素材库 B",
                items=second_items,
            )
            first_plan = base / "plan-a.json"
            second_plan = base / "plan-b.json"
            _write_single_sheet_plan(first_plan, first_sheet)
            _write_single_sheet_plan(second_plan, second_sheet)
            default_refs = base / "references" / "seedream-grid"
            _create_synthetic_grid(first_plan, default_refs)
            _create_synthetic_grid(second_plan, default_refs)
            env = {**os.environ, "PYTHONUTF8": "1"}
            env.pop("ARK_API_KEY", None)
            for plan in (first_plan, second_plan):
                process = subprocess.run(
                    [
                        sys.executable,
                        str(WRAPPER),
                        "grid-process",
                        "--plan",
                        str(plan),
                    ],
                    cwd=base,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    env=env,
                    check=False,
                )
                self.assertEqual(process.returncode, 0, msg=process.stderr)
                self.assertIn("统一素材库", process.stdout)

            output = base / "dist" / "grid-pixel-assets"
            manifest = json.loads(
                (output / "manifest.json").read_text(encoding="utf-8")
            )
            self.assertEqual(manifest["totals"]["assets"], 18)
            self.assertEqual(manifest["totals"]["references"], 2)
            html = (output / "catalog.html").read_text(encoding="utf-8")
            self.assertIn("wrapper_library_first", html)
            self.assertIn("wrapper_library_second", html)
            self.assertEqual(len(list((output / "sprites").rglob("*.png"))), 18)
            verify = subprocess.run(
                [sys.executable, str(WRAPPER), "verify", str(output)],
                cwd=base,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                check=False,
            )
            self.assertEqual(verify.returncode, 0, msg=verify.stderr)

    def test_wrapper_config_init_and_show_are_redacted(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            config_path = base / "pixel-forge-config.json"
            env = {
                key: value
                for key, value in os.environ.items()
                if not key.endswith("_API_KEY") and key != "REPLICATE_API_TOKEN"
            }
            env["PYTHONUTF8"] = "1"
            init = subprocess.run(
                [
                    sys.executable,
                    str(WRAPPER),
                    "config",
                    "init",
                    "--out",
                    str(config_path),
                    "--force",
                ],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                check=False,
            )
            self.assertEqual(init.returncode, 0, msg=init.stderr)
            self.assertTrue(config_path.is_file())
            show = subprocess.run(
                [
                    sys.executable,
                    str(WRAPPER),
                    "config",
                    "show",
                    "--config",
                    str(config_path),
                ],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                check=False,
            )
            self.assertEqual(show.returncode, 0, msg=show.stderr)
            self.assertIn("默认供应商：ark", show.stdout)
            self.assertIn("Key 未配置", show.stdout)


if __name__ == "__main__":
    unittest.main()

