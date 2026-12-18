"""像素素材渲染、清单生成与打包校验。"""

from __future__ import annotations

import hashlib
import json
import random
import re
import shutil
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from . import __version__
from .catalog import (
    CATALOG,
    CATEGORY_LABELS,
    AssetSpec,
    is_valid_category_slug,
    resolve_category_colors,
    resolve_category_labels,
)
from .palette import Palette, get_theme
from .templates_equipment import EQUIPMENT_TEMPLATES
from .templates_items import ITEM_TEMPLATES
from .templates_weapons import WEAPON_TEMPLATES

MIN_SIZE = 16
MAX_SIZE = 64
TEMPLATES: dict[str, tuple[str, ...]] = {
    **WEAPON_TEMPLATES,
    **EQUIPMENT_TEMPLATES,
    **ITEM_TEMPLATES,
}


@dataclass(frozen=True)
class RenderedAsset:
    """内存中的单件渲染结果。"""

    spec: AssetSpec
    image: Image.Image
    logical_width: int
    logical_height: int
    palette: Palette


@dataclass(frozen=True)
class VerificationResult:
    """打包目录校验结果。"""

    ok: bool
    asset_count: int
    checked_files: int
    errors: tuple[str, ...]


def _seed_for(text: str) -> int:
    return int(hashlib.sha256(text.encode("utf-8")).hexdigest()[:12], 16)


def validate_template_library() -> None:
    """在渲染前校验所有模板的行宽、高度、尺寸和字符。"""

    allowed_chars = set(get_theme("iron").as_mapping().keys())
    errors: list[str] = []
    for name, rows in TEMPLATES.items():
        if not rows:
            errors.append(f"模板 {name} 为空")
            continue
        width = len(rows[0])
        height = len(rows)
        if not MIN_SIZE <= width <= MAX_SIZE:
            errors.append(f"模板 {name} 宽度 {width} 超出 {MIN_SIZE}..{MAX_SIZE}")
        if not MIN_SIZE <= height <= MAX_SIZE:
            errors.append(f"模板 {name} 高度 {height} 超出 {MIN_SIZE}..{MAX_SIZE}")
        for row_index, row in enumerate(rows):
            if len(row) != width:
                errors.append(
                    f"模板 {name} 第 {row_index} 行宽度为 {len(row)}，应为 {width}"
                )
            illegal = sorted(set(row) - allowed_chars)
            if illegal:
                errors.append(f"模板 {name} 第 {row_index} 行含非法字符 {illegal}")
    if errors:
        raise ValueError("模板库校验失败：\n" + "\n".join(errors))


def validate_catalog() -> None:
    """校验目录中的 ID、造型引用和输出尺寸。"""

    errors: list[str] = []
    seen_ids: set[str] = set()
    for spec in CATALOG:
        if spec.id in seen_ids:
            errors.append(f"素材 ID 重复：{spec.id}")
        seen_ids.add(spec.id)
        if spec.category not in CATEGORY_LABELS:
            errors.append(f"素材 {spec.id} 使用未知分类：{spec.category}")
        if spec.archetype not in TEMPLATES:
            errors.append(f"素材 {spec.id} 引用未知模板：{spec.archetype}")
            continue
        get_theme(spec.theme)
        if spec.scale < 1:
            errors.append(f"素材 {spec.id} 的缩放倍数必须为正整数")
        rows = TEMPLATES[spec.archetype]
        width, height = len(rows[0]) * spec.scale, len(rows) * spec.scale
        if not (MIN_SIZE <= width <= MAX_SIZE and MIN_SIZE <= height <= MAX_SIZE):
            errors.append(
                f"素材 {spec.id} 输出尺寸 {width}x{height} 超出 "
                f"{MIN_SIZE}..{MAX_SIZE}"
            )
    if errors:
        raise ValueError("素材目录校验失败：\n" + "\n".join(errors))


def _is_transparent(image: Image.Image, x: int, y: int) -> bool:
    return image.getpixel((x, y))[3] == 0


def _add_sparkles(
    image: Image.Image,
    count: int,
    palette: Palette,
    seed: int,
) -> None:
    """在完全留白的边缘区域添加确定性星屑，不引入半透明像素。"""

    if count <= 0:
        return
    width, height = image.size
    rng = random.Random(seed ^ 0x5A17C0DE)
    candidates: list[tuple[int, int]] = []
    for y in range(1, height - 1):
        for x in range(1, width - 1):
            neighborhood = image.crop(
                (max(0, x - 1), max(0, y - 1), min(width, x + 2), min(height, y + 2))
            )
            if neighborhood.getbbox() is None:
                candidates.append((x, y))

    rng.shuffle(candidates)
    chosen: list[tuple[int, int]] = []
    for point in candidates:
        if all(abs(point[0] - other[0]) + abs(point[1] - other[1]) >= 3 for other in chosen):
            chosen.append(point)
            if len(chosen) >= count:
                break

    glow = palette.accent[2]
    dim = palette.accent[1]
    bright = palette.white
    for index, (x, y) in enumerate(chosen):
        image.putpixel((x, y), bright if index % 2 == 0 else glow)
        if count >= 3 and index % 2 == 0:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if (
                    0 <= nx < width
                    and 0 <= ny < height
                    and _is_transparent(image, nx, ny)
                ):
                    image.putpixel((nx, ny), dim)


def render_asset(spec: AssetSpec) -> RenderedAsset:
    """将单件目录项渲染为最终尺寸的 RGBA 图像。"""

    try:
        rows = TEMPLATES[spec.archetype]
    except KeyError as exc:
        raise ValueError(f"素材 {spec.id} 引用未知模板：{spec.archetype}") from exc
    palette = get_theme(spec.theme)
    mapping = palette.as_mapping()
    logical_width = len(rows[0])
    logical_height = len(rows)
    logical = Image.new("RGBA", (logical_width, logical_height), (0, 0, 0, 0))
    pixels = logical.load()
    for y, row in enumerate(rows):
        if len(row) != logical_width:
            raise ValueError(f"模板 {spec.archetype} 第 {y} 行宽度不一致")
        for x, token in enumerate(row):
            if token not in mapping:
                raise ValueError(f"模板 {spec.archetype} 含未知字符：{token!r}")
            pixels[x, y] = mapping[token]

    _add_sparkles(logical, spec.sparkles, palette, _seed_for(spec.id))
    width = logical_width * spec.scale
    height = logical_height * spec.scale
    final = logical.resize((width, height), Image.Resampling.NEAREST)
    final.info.clear()
    return RenderedAsset(
        spec=spec,
        image=final,
        logical_width=logical_width,
        logical_height=logical_height,
        palette=palette,
    )


def _rgba_to_hex(color: tuple[int, int, int, int]) -> str:
    return f"#{color[0]:02x}{color[1]:02x}{color[2]:02x}"


def inspect_image(image: Image.Image) -> dict[str, Any]:
    """提取颜色、边界和透明度元数据。"""

    rgba = image.convert("RGBA")
    pixels = list(rgba.getdata())
    color_counts = Counter(_rgba_to_hex(pixel) for pixel in pixels if pixel[3] != 0)
    bbox = rgba.getbbox()
    bbox_data: dict[str, int] | None
    if bbox is None:
        bbox_data = None
    else:
        bbox_data = {
            "x": bbox[0],
            "y": bbox[1],
            "width": bbox[2] - bbox[0],
            "height": bbox[3] - bbox[1],
        }
    return {
        "width": rgba.width,
        "height": rgba.height,
        "alpha_values": sorted(set(pixel[3] for pixel in pixels)),
        "bbox": bbox_data,
        "palette_count": len(color_counts),
        "colors": [
            {"hex": color, "pixels": count}
            for color, count in sorted(
                color_counts.items(), key=lambda item: (-item[1], item[0])
            )
        ],
    }


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_output_directory_path(out_dir: Path) -> Path:
    """校验输出路径不是磁盘根目录或过于宽泛的目录。"""

    resolved = out_dir.resolve()
    if resolved == Path(resolved.anchor) or len(resolved.parts) < 3:
        raise ValueError(f"拒绝写入过于靠近磁盘根目录的路径：{resolved}")
    return resolved


def _prepare_output_directory(out_dir: Path, force: bool) -> None:
    _validate_output_directory_path(out_dir)
    if out_dir.exists():
        if not force:
            raise FileExistsError(
                f"输出目录已存在：{out_dir}。请使用 --force 覆盖，或指定新的 --out。"
            )
        if not out_dir.is_dir():
            raise ValueError(f"输出路径不是目录：{out_dir}")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)


def build_pack(out_dir: str | Path, force: bool = False) -> dict[str, Any]:
    """生成完整素材包、图集、预览页与清单，并返回清单数据。"""

    validate_template_library()
    validate_catalog()
    output = Path(out_dir)
    _prepare_output_directory(output, force)

    sprites_dir = output / "sprites"
    sheets_dir = output / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)

    rendered_assets: list[RenderedAsset] = []
    asset_records: list[dict[str, Any]] = []
    by_category: Counter[str] = Counter()

    for spec in CATALOG:
        rendered = render_asset(spec)
        rendered_assets.append(rendered)
        category_dir = sprites_dir / spec.category
        category_dir.mkdir(parents=True, exist_ok=True)
        relative_path = Path("sprites") / spec.category / f"{spec.id}.png"
        target = output / relative_path
        rendered.image.save(target, format="PNG", optimize=True)
        info = inspect_image(rendered.image)
        by_category[spec.category] += 1
        record = {
            "id": spec.id,
            "name": spec.name,
            "english_name": spec.english_name,
            "category": spec.category,
            "category_label": CATEGORY_LABELS[spec.category],
            "archetype": spec.archetype,
            "theme": spec.theme,
            "theme_label": rendered.palette.label,
            "scale": spec.scale,
            "logical_width": rendered.logical_width,
            "logical_height": rendered.logical_height,
            "width": info["width"],
            "height": info["height"],
            "size": f"{info['width']}x{info['height']}",
            "description": spec.description,
            "tags": list(spec.tags),
            "sparkles": spec.sparkles,
            "file": relative_path.as_posix(),
            "sha256": _sha256_file(target),
            "transparent_background": True,
            "alpha_values": info["alpha_values"],
            "bbox": info["bbox"],
            "palette_count": info["palette_count"],
            "colors": info["colors"],
        }
        asset_records.append(record)

    # 延迟导入，避免图集模块与核心渲染模块循环依赖。
    from .sheets import build_sheets_and_preview

    manifest: dict[str, Any] = {
        "schema_version": 1,
        "generator": {
            "name": "Pixel Forge",
            "version": __version__,
            "mode": "deterministic-template-palette-raster",
            "dependency": "Pillow",
        },
        "size_policy": {
            "min_width": MIN_SIZE,
            "max_width": MAX_SIZE,
            "min_height": MIN_SIZE,
            "max_height": MAX_SIZE,
            "note": "每个素材的宽高均在 16 到 64 像素之间",
        },
        "category_labels": resolve_category_labels(
            tuple(CATEGORY_LABELS),
            CATEGORY_LABELS,
        ),
        "category_colors": resolve_category_colors(tuple(CATEGORY_LABELS)),
        "totals": {
            "assets": len(asset_records),
            "by_category": {
                key: by_category[key] for key in CATEGORY_LABELS
            },
        },
        "assets": asset_records,
        "sheets": {},
        "preview": {},
    }
    build_sheets_and_preview(output, rendered_assets, manifest)

    manifest_path = output / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


def verify_pack(pack_dir: str | Path) -> VerificationResult:
    """校验已生成素材包的结构、像素规则、哈希与引用。"""

    root = Path(pack_dir)
    errors: list[str] = []
    checked_files = 0
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        return VerificationResult(False, 0, 0, (f"缺少清单文件：{manifest_path}",))
    try:
        manifest_text = manifest_path.read_text(encoding="utf-8")
        manifest = json.loads(manifest_text)
    except (OSError, json.JSONDecodeError) as exc:
        return VerificationResult(False, 0, 0, (f"无法读取清单：{exc}",))

    if manifest.get("schema_version") not in {1, 2, 3, 4}:
        errors.append("schema_version 必须为 1、2、3 或 4")
    if "Bearer " in manifest_text or re.search(
        r"ark-[0-9a-f]{8}-[0-9a-f-]{20,}",
        manifest_text,
        re.IGNORECASE,
    ):
        errors.append("清单疑似包含接口密钥或认证头")
    assets = manifest.get("assets")
    if not isinstance(assets, list):
        return VerificationResult(False, 0, 0, ("清单 assets 不是数组",))

    expected_total = manifest.get("totals", {}).get("assets")
    if expected_total != len(assets):
        errors.append(f"totals.assets={expected_total} 与素材数量 {len(assets)} 不一致")

    seen_ids: set[str] = set()
    referenced_files: set[str] = set()
    category_counts: Counter[str] = Counter()

    for index, asset in enumerate(assets):
        label = asset.get("id", f"#{index}")
        asset_id = asset.get("id")
        if not isinstance(asset_id, str) or not asset_id:
            errors.append(f"第 {index} 个素材缺少有效 id")
            continue
        if asset_id in seen_ids:
            errors.append(f"素材 ID 重复：{asset_id}")
        seen_ids.add(asset_id)
        category = asset.get("category")
        if not is_valid_category_slug(category):
            errors.append(f"{label} 分类非法：{category}")
        else:
            category_counts[category] += 1
        relative = asset.get("file")
        if not isinstance(relative, str):
            errors.append(f"{label} 缺少 file")
            continue
        if relative in referenced_files:
            errors.append(f"{label} 重复引用文件：{relative}")
        referenced_files.add(relative)
        file_path = root / relative
        if not file_path.is_file():
            errors.append(f"{label} 文件不存在：{relative}")
            continue
        checked_files += 1
        digest = _sha256_file(file_path)
        if digest != asset.get("sha256"):
            errors.append(f"{label} SHA-256 与清单不一致")
        try:
            with Image.open(file_path) as image:
                if image.format != "PNG":
                    errors.append(f"{label} 不是 PNG 文件")
                if image.mode != "RGBA":
                    errors.append(f"{label} 模式为 {image.mode}，应为 RGBA")
                    continue
                width, height = image.size
                if width != asset.get("width") or height != asset.get("height"):
                    errors.append(
                        f"{label} 实际尺寸 {width}x{height} 与清单 "
                        f"{asset.get('width')}x{asset.get('height')} 不一致"
                    )
                if not (MIN_SIZE <= width <= MAX_SIZE and MIN_SIZE <= height <= MAX_SIZE):
                    errors.append(f"{label} 尺寸 {width}x{height} 超出 16..64")
                info = inspect_image(image)
                alpha_values = info["alpha_values"]
                if alpha_values not in ([0, 255], [255]):
                    errors.append(
                        f"{label} Alpha 只能为透明的 0/255 或完全不透明的 255，"
                        f"实际为 {alpha_values}"
                    )
                if asset.get("alpha_values") not in (None, alpha_values):
                    errors.append(f"{label} alpha_values 与清单不一致")
                if asset.get("transparent_background") is False and alpha_values != [255]:
                    errors.append(f"{label} 声明为不透明素材，但包含透明像素")
                if info["bbox"] is None:
                    errors.append(f"{label} 为空白图像")
                if info["bbox"] != asset.get("bbox"):
                    errors.append(f"{label} 像素边界框与清单不一致")
                if info["palette_count"] != asset.get("palette_count"):
                    errors.append(f"{label} 色彩数量与清单不一致")
                if info["colors"] != asset.get("colors"):
                    errors.append(f"{label} 颜色统计与清单不一致")
        except OSError as exc:
            errors.append(f"{label} 无法读取 PNG：{exc}")

    declared_counts = manifest.get("totals", {}).get("by_category", {})
    if not isinstance(declared_counts, dict):
        errors.append("清单 totals.by_category 不是对象")
    else:
        categories_to_check = set(declared_counts) | set(category_counts)
        for category in sorted(categories_to_check):
            declared = declared_counts.get(category, 0)
            actual = category_counts[category]
            if declared != actual:
                errors.append(
                    f"分类 {category} 计数不一致：清单 {declared}，实际 {actual}"
                )

    sprite_root = root / "sprites"
    physical_files = {
        path.relative_to(root).as_posix()
        for path in sprite_root.rglob("*.png")
    } if sprite_root.exists() else set()
    extra_files = sorted(physical_files - referenced_files)
    missing_files = sorted(referenced_files - physical_files)
    for relative in extra_files:
        errors.append(f"发现清单未引用的多余素材：{relative}")
    for relative in missing_files:
        errors.append(f"清单引用但磁盘缺失的素材：{relative}")

    reference_files: dict[str, dict[str, Any]] = {}
    reference_metadata_files: set[str] = set()
    for asset in assets:
        source = asset.get("source")
        if not isinstance(source, dict):
            continue
        relative_reference = source.get("reference_file")
        relative_metadata = source.get("reference_metadata")
        if not isinstance(relative_reference, str) or not isinstance(
            relative_metadata, str
        ):
            errors.append(f"{asset.get('id', '未知素材')} 的 source 引用字段不完整")
            continue
        reference_files[relative_reference] = source
        reference_metadata_files.add(relative_metadata)

    for relative_reference, source in sorted(reference_files.items()):
        reference_path = root / relative_reference
        if not reference_path.is_file():
            errors.append(f"模型参考图不存在：{relative_reference}")
            continue
        checked_files += 1
        expected_sha = source.get("reference_sha256")
        if _sha256_file(reference_path) != expected_sha:
            errors.append(f"模型参考图 SHA-256 不一致：{relative_reference}")
        try:
            with Image.open(reference_path) as reference_image:
                if reference_image.format != "PNG":
                    errors.append(f"模型参考图不是 PNG：{relative_reference}")
                if reference_image.mode != "RGBA":
                    errors.append(f"模型参考图不是 RGBA：{relative_reference}")
                expected_size = source.get("reference_size")
                if (
                    isinstance(expected_size, list)
                    and len(expected_size) == 2
                    and list(reference_image.size) != expected_size
                ):
                    errors.append(
                        f"模型参考图尺寸与清单不一致：{relative_reference}"
                    )
        except OSError as exc:
            errors.append(f"模型参考图无法读取：{relative_reference}：{exc}")

    for relative_metadata in sorted(reference_metadata_files):
        metadata_path = root / relative_metadata
        if not metadata_path.is_file():
            errors.append(f"模型参考图元数据不存在：{relative_metadata}")
            continue
        checked_files += 1
        try:
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"模型参考图元数据无法读取：{relative_metadata}：{exc}")
            continue
        if (
            not isinstance(metadata, dict)
            or not metadata.get("provider")
            or not metadata.get("model")
        ):
            errors.append(f"模型参考图元数据缺少 provider 或 model：{relative_metadata}")

    references_root = root / "references"
    physical_references = (
        {
            path.relative_to(root).as_posix()
            for path in references_root.rglob("*.png")
            if path.parent != references_root
        }
        if references_root.exists()
        else set()
    )
    declared_references = set(reference_files)
    for relative in sorted(physical_references - declared_references):
        errors.append(f"发现清单未引用的模型参考图：{relative}")
    for relative in sorted(declared_references - physical_references):
        errors.append(f"清单引用但磁盘缺失的模型参考图：{relative}")
    declared_reference_count = manifest.get("totals", {}).get("references")
    if declared_reference_count is not None and declared_reference_count != len(declared_references):
        errors.append(
            f"参考图计数不一致：清单 {declared_reference_count}，"
            f"实际 {len(declared_references)}"
        )

    for sheet_name, sheet_meta in manifest.get("sheets", {}).items():
        relative = sheet_meta.get("file")
        if not isinstance(relative, str):
            errors.append(f"图集 {sheet_name} 缺少 file")
            continue
        sheet_path = root / relative
        if not sheet_path.is_file():
            errors.append(f"图集 {sheet_name} 不存在：{relative}")
            continue
        checked_files += 1
        try:
            with Image.open(sheet_path) as image:
                expected = (
                    sheet_meta.get("columns", 0) * sheet_meta.get("cell_size", 0),
                    sheet_meta.get("rows", 0) * sheet_meta.get("cell_size", 0),
                )
                if image.size != expected:
                    errors.append(
                        f"图集 {sheet_name} 尺寸 {image.size} 与预期 {expected} 不一致"
                    )
                if image.mode != "RGBA":
                    errors.append(f"图集 {sheet_name} 不是 RGBA")
        except OSError as exc:
            errors.append(f"图集 {sheet_name} 无法读取：{exc}")

    for key in ("contact_sheet", "catalog"):
        relative = manifest.get("preview", {}).get(key)
        if not isinstance(relative, str) or not (root / relative).is_file():
            errors.append(f"预览产物缺失：{key}={relative}")
        else:
            checked_files += 1

    return VerificationResult(
        ok=not errors,
        asset_count=len(assets),
        checked_files=checked_files,
        errors=tuple(errors),
    )


def manifest_summary(manifest: dict[str, Any]) -> str:
    """生成适合命令行展示的简短摘要。"""

    totals = manifest["totals"]
    category_labels = manifest.get("category_labels") or CATEGORY_LABELS
    categories = "，".join(
        f"{category_labels.get(key, CATEGORY_LABELS.get(key, key))} {value} 件"
        for key, value in totals["by_category"].items()
    )
    return f"共 {totals['assets']} 件素材（{categories}）"

