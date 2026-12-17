"""插件清单、技能入口和独立脚本执行测试。"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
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
    cell = size // 3
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(canvas)
    for index in range(9):
        column = index % 3
        row = index // 3
        cx = column * cell + cell // 2
        cy = row * cell + cell // 2
        color = (80 + index * 15, 110 + index * 7 % 100, 210 - index * 9, 255)
        points = [(cx, cy - 38), (cx + 38, cy), (cx, cy + 38), (cx - 38, cy)]
        draw.polygon(points, fill=(24, 22, 34, 255))
        draw.ellipse((cx - 25, cy - 25, cx + 25, cy + 25), fill=color)
        draw.rectangle((cx - 5, cy - 5, cx + 5, cy + 5), fill=(246, 220, 120, 255))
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
        self.assertIn("ARK_API_KEY", skill_text)
        metadata = (skill_dir / "agents" / "openai.yaml").read_text(encoding="utf-8")
        self.assertIn('display_name: "Pixel Asset Forge"', metadata)
        self.assertIn("$pixel-asset-forge", metadata)
        self.assertTrue((skill_dir / "scripts" / "pixel_assets.py").is_file())
        self.assertTrue((skill_dir / "references" / "workflow.md").is_file())
        self.assertTrue((skill_dir / "references" / "prompt-patterns.md").is_file())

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

