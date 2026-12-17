"""3×3 九宫格生图参考与 16×16 至 64×64 素材包构建。"""

from __future__ import annotations

import json
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw

from .catalog import CATEGORY_LABELS
from .generator import (
    MAX_SIZE,
    MIN_SIZE,
    _prepare_output_directory,
    _sha256_file,
    inspect_image,
)
from .grid_catalog import (
    GRID_CELL_COUNT,
    GRID_COLUMNS,
    GRID_ROWS,
    GRID_SHEETS,
    GridSheetSpec,
    validate_grid_sheets,
)
from .grid_processor import ProcessedGridAsset, process_grid_item
from .image_client import ImageGenerationClient, ImageGenerationError
from .model_config import load_model_config, resolve_provider
from .sheets import (
    CONTACT_BG,
    CONTACT_CHECK_A,
    CONTACT_CHECK_B,
    CONTACT_LINE,
    CONTACT_MUTED,
    CONTACT_TEXT,
    _load_font,
    build_sheets_and_preview,
)

ProgressCallback = Callable[[str], None]


@dataclass(frozen=True)
class GridReferenceArtifact:
    """一张 3×3 九宫格参考图及其元数据。"""

    sheet: GridSheetSpec
    image_path: Path
    metadata_path: Path
    metadata: dict[str, Any]
    generated: bool
    background_mode: str


def grid_reference_path(refs_dir: str | Path, sheet: GridSheetSpec) -> Path:
    return Path(refs_dir) / f"{sheet.id}.png"


def _load_artifact(
    sheet: GridSheetSpec,
    image_path: Path,
    *,
    generated: bool,
) -> GridReferenceArtifact:
    metadata_path = image_path.with_suffix(".json")
    if not image_path.is_file():
        raise FileNotFoundError(f"缺少九宫格参考图：{image_path}")
    if not metadata_path.is_file():
        raise FileNotFoundError(f"缺少九宫格元数据：{metadata_path}")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取九宫格元数据：{metadata_path}：{exc}") from exc
    try:
        with Image.open(image_path) as image:
            image.verify()
        with Image.open(image_path) as image:
            if image.mode != "RGBA":
                raise ValueError(f"九宫格不是 RGBA：{image_path}")
            histogram = image.getchannel("A").histogram()
            transparent_ratio = sum(histogram[:40]) / max(1, sum(histogram))
    except OSError as exc:
        raise ValueError(f"九宫格参考图损坏：{image_path}：{exc}") from exc
    return GridReferenceArtifact(
        sheet=sheet,
        image_path=image_path,
        metadata_path=metadata_path,
        metadata=metadata,
        generated=generated,
        background_mode="alpha" if transparent_ratio >= 0.08 else "border-key",
    )


def _select_sheets(
    sheets: tuple[GridSheetSpec, ...],
    only: set[str] | None,
) -> tuple[GridSheetSpec, ...]:
    if not only:
        return sheets
    known = {sheet.id for sheet in sheets}
    unknown = sorted(only - known)
    if unknown:
        raise ValueError(f"未知九宫格 ID：{', '.join(unknown)}")
    return tuple(sheet for sheet in sheets if sheet.id in only)


def generate_grid_references(
    refs_dir: str | Path,
    *,
    sheets: tuple[GridSheetSpec, ...] | None = None,
    provider_name: str | None = None,
    config_path: str | Path | None = None,
    only: set[str] | None = None,
    workers: int = 2,
    refresh: bool = False,
    progress: ProgressCallback | None = None,
) -> list[GridReferenceArtifact]:
    """每张九宫格只发一次请求；已有文件默认复用。"""

    all_sheets = sheets or GRID_SHEETS
    validate_grid_sheets(all_sheets)
    selected = _select_sheets(all_sheets, only)
    root = Path(refs_dir)
    artifacts: list[GridReferenceArtifact] = []
    pending: list[GridSheetSpec] = []
    for sheet in selected:
        image_path = grid_reference_path(root, sheet)
        metadata_path = image_path.with_suffix(".json")
        if not refresh and image_path.is_file() and metadata_path.is_file():
            artifacts.append(_load_artifact(sheet, image_path, generated=False))
            if progress:
                progress(f"复用九宫格：{sheet.name}（{sheet.id}）")
        else:
            pending.append(sheet)

    provider = None
    if pending:
        model_config = load_model_config(config_path)
        provider = resolve_provider(model_config, provider_name)
        # 在创建线程前完成 Key 与 endpoint/model 校验。
        ImageGenerationClient(provider)
        if progress:
            progress(
                f"生图配置：{provider.name} / {provider.type} / {provider.model}  "
                "API Key 已配置"
            )

    def generate_one(sheet: GridSheetSpec) -> GridReferenceArtifact:
        if provider is None:
            raise ImageGenerationError("内部错误：缺少已解析的生图供应商")
        image_path = grid_reference_path(root, sheet)
        image_path.parent.mkdir(parents=True, exist_ok=True)
        staging_path = image_path.with_name(f"{image_path.stem}.next.png")
        staging_metadata = staging_path.with_suffix(".json")
        staging_path.unlink(missing_ok=True)
        staging_metadata.unlink(missing_ok=True)
        try:
            ImageGenerationClient(provider).generate(
                sheet.prompt,
                staging_path,
                size="1K",
            )
            staging_path.replace(image_path)
            staging_metadata.replace(image_path.with_suffix(".json"))
        finally:
            staging_path.unlink(missing_ok=True)
            staging_metadata.unlink(missing_ok=True)
        return _load_artifact(sheet, image_path, generated=True)

    errors: list[str] = []
    if pending:
        bounded_workers = max(1, min(len(pending), 2, workers))
        with ThreadPoolExecutor(max_workers=bounded_workers) as executor:
            futures = {executor.submit(generate_one, sheet): sheet for sheet in pending}
            for future in as_completed(futures):
                sheet = futures[future]
                try:
                    artifact = future.result()
                except Exception as exc:  # noqa: BLE001 - 汇总单张失败
                    errors.append(f"{sheet.id}：{exc}")
                    if progress:
                        progress(f"生成失败：{sheet.name}（{sheet.id}）")
                    continue
                artifacts.append(artifact)
                if progress:
                    image_meta = artifact.metadata.get("image", {})
                    progress(
                        f"生成完成：{sheet.name}  "
                        f"{image_meta.get('width')}×{image_meta.get('height')}  "
                        f"{artifact.metadata.get('elapsed_seconds', '?')} 秒"
                    )

    if errors:
        raise ImageGenerationError("九宫格参考图生成失败：\n" + "\n".join(errors))
    order = {sheet.id: index for index, sheet in enumerate(all_sheets)}
    artifacts.sort(key=lambda item: order[item.sheet.id])
    return artifacts


def _draw_checker(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    size: int = 10,
) -> None:
    left, top, right, bottom = box
    for y in range(top, bottom, size):
        for x in range(left, right, size):
            color = (
                CONTACT_CHECK_A
                if ((x - left) // size + (y - top) // size) % 2 == 0
                else CONTACT_CHECK_B
            )
            draw.rectangle(
                (x, y, min(x + size - 1, right - 1), min(y + size - 1, bottom - 1)),
                fill=color,
            )


def build_grid_reference_preview(
    destination: Path,
    artifacts: list[GridReferenceArtifact],
) -> None:
    """生成两张 1K 九宫格的并排人工验收图。"""

    margin = 40
    gap = 24
    card_width = 560
    preview_height = 560
    card_height = 650
    columns = 2
    width = margin * 2 + columns * card_width + gap
    height = 118 + card_height + margin
    canvas = Image.new("RGB", (width, height), CONTACT_BG)
    draw = ImageDraw.Draw(canvas)
    title_font = _load_font(28, bold=True)
    subtitle_font = _load_font(13)
    name_font = _load_font(17, bold=True)
    meta_font = _load_font(11)
    draw.text((margin, 24), "MODEL 3×3 GRID REFERENCES", fill=CONTACT_TEXT, font=_load_font(12, bold=True))
    draw.text((margin, 44), "Minecraft 魔法物品九宫格参考图", fill=CONTACT_TEXT, font=title_font)
    draw.text(
        (margin, 84),
        f"{len(artifacts)} 次模型调用 · 每张 3×3 · 每格 1 个物品 · "
        "1024×1024 RGBA · 1K 参考图",
        fill=CONTACT_MUTED,
        font=subtitle_font,
    )
    for index, artifact in enumerate(artifacts):
        left = margin + index * (card_width + gap)
        top = 118
        right = left + card_width
        bottom = top + card_height
        draw.rounded_rectangle(
            (left, top, right, bottom),
            radius=8,
            fill="#1f1e1a",
            outline=CONTACT_LINE,
            width=1,
        )
        preview_box = (left + 10, top + 10, right - 10, top + preview_height)
        _draw_checker(draw, preview_box, size=10)
        draw.rectangle(preview_box, outline=CONTACT_LINE, width=1)
        with Image.open(artifact.image_path) as opened:
            image = opened.convert("RGBA")
        image = image.resize((preview_height - 20, preview_height - 20), Image.Resampling.LANCZOS)
        canvas.paste(image, (left + 10, top + 10), image)
        draw.text((left + 14, top + preview_height + 16), artifact.sheet.name, fill=CONTACT_TEXT, font=name_font)
        image_meta = artifact.metadata.get("image", {})
        meta = (
            f"{image_meta.get('width', '?')}×{image_meta.get('height', '?')}  "
            f"{artifact.sheet.id}  3 列 × 3 行"
        )
        draw.text((left + 14, top + preview_height + 46), meta, fill=CONTACT_MUTED, font=meta_font)
        background_note = (
            "原生透明 RGBA：直接按 Alpha 裁切"
            if artifact.background_mode == "alpha"
            else "不透明纯白底：代码从单元格边界连通移除"
        )
        draw.text((left + 14, top + preview_height + 66), background_note, fill=CONTACT_MUTED, font=meta_font)
    canvas.save(destination, format="PNG", optimize=True)


def build_grid_pack(
    refs_dir: str | Path,
    out_dir: str | Path,
    *,
    sheets: tuple[GridSheetSpec, ...] | None = None,
    force: bool = False,
) -> dict[str, Any]:
    """将九宫格参考图裁切处理为计划指定尺寸的像素素材。"""

    all_sheets = sheets or GRID_SHEETS
    validate_grid_sheets(all_sheets)
    reference_root = Path(refs_dir)
    source_artifacts: list[GridReferenceArtifact] = []
    missing: list[str] = []
    for sheet in all_sheets:
        path = grid_reference_path(reference_root, sheet)
        try:
            source_artifacts.append(_load_artifact(sheet, path, generated=False))
        except (FileNotFoundError, ValueError) as exc:
            missing.append(f"{sheet.id}：{exc}")
    if missing:
        raise FileNotFoundError(
            "九宫格参考图不完整，请先执行 grid-generate：\n" + "\n".join(missing)
        )

    output = Path(out_dir)
    _prepare_output_directory(output, force)
    sprites_dir = output / "sprites"
    references_out = output / "references"
    grids_out = references_out / "grids"
    grids_out.mkdir(parents=True, exist_ok=True)

    processed_assets: list[ProcessedGridAsset] = []
    asset_records: list[dict[str, Any]] = []
    sheet_records: list[dict[str, Any]] = []
    copied_artifacts: list[GridReferenceArtifact] = []
    by_category: Counter[str] = Counter()

    for artifact in source_artifacts:
        sheet = artifact.sheet
        copied_image = grids_out / artifact.image_path.name
        copied_metadata = grids_out / artifact.metadata_path.name
        shutil.copy2(artifact.image_path, copied_image)
        shutil.copy2(artifact.metadata_path, copied_metadata)
        copied_artifacts.append(
            GridReferenceArtifact(
                sheet=sheet,
                image_path=copied_image,
                metadata_path=copied_metadata,
                metadata=artifact.metadata,
                generated=artifact.generated,
                background_mode=artifact.background_mode,
            )
        )
        rel_image = copied_image.relative_to(output).as_posix()
        rel_metadata = copied_metadata.relative_to(output).as_posix()
        image_meta = artifact.metadata.get("image", {})
        sheet_records.append(
            {
                "id": sheet.id,
                "name": sheet.name,
                "english_name": sheet.english_name,
                "description": sheet.description,
                "prompt": sheet.prompt,
                "provider": artifact.metadata.get("provider", "unknown"),
                "adapter": artifact.metadata.get("adapter", "unknown"),
                "endpoint": artifact.metadata.get("endpoint", ""),
                "model": artifact.metadata.get("model", "unknown"),
                "request": artifact.metadata.get("request", {}),
                "file": rel_image,
                "metadata_file": rel_metadata,
                "sha256": _sha256_file(copied_image),
                "width": image_meta.get("width"),
                "height": image_meta.get("height"),
                "grid": {
                    "columns": GRID_COLUMNS,
                    "rows": GRID_ROWS,
                    "cell_count": GRID_CELL_COUNT,
                    "item_map": [
                        {
                            "cell_index": item.cell_index,
                            "row": item.row,
                            "column": item.column,
                            "item_id": item.id,
                            "name": item.name,
                            "category": item.category,
                        }
                        for item in sheet.items
                    ],
                },
                "elapsed_seconds": artifact.metadata.get("elapsed_seconds"),
                "background_mode": artifact.background_mode,
            }
        )

        for item in sheet.items:
            processed = process_grid_item(copied_image, sheet, item)
            processed_assets.append(processed)
            category_dir = sprites_dir / item.category
            category_dir.mkdir(parents=True, exist_ok=True)
            relative_path = Path("sprites") / item.category / f"{item.id}.png"
            target = output / relative_path
            processed.image.save(target, format="PNG", optimize=True)
            info = inspect_image(processed.image)
            by_category[item.category] += 1
            asset_records.append(
                {
                    "id": item.id,
                    "name": item.name,
                    "english_name": item.english_name,
                    "category": item.category,
                    "category_label": CATEGORY_LABELS[item.category],
                    "archetype": item.archetype,
                    "theme": f"grid_{sheet.final_size}",
                    "theme_label": "Minecraft 魔法",
                    "variant": f"grid{sheet.final_size}",
                    "scale": 1,
                    "logical_width": processed.logical_width,
                    "logical_height": processed.logical_height,
                    "width": info["width"],
                    "height": info["height"],
                    "size": f"{info['width']}x{info['height']}",
                    "description": processed.spec.description,
                    "tags": list(processed.spec.tags),
                    "sparkles": 0,
                    "file": relative_path.as_posix(),
                    "sha256": _sha256_file(target),
                    "transparent_background": True,
                    "alpha_values": info["alpha_values"],
                    "bbox": info["bbox"],
                    "palette_count": info["palette_count"],
                    "colors": info["colors"],
                    "source": {
                        "kind": "model-3x3-grid",
                        "provider": artifact.metadata.get("provider", "unknown"),
                        "adapter": artifact.metadata.get("adapter", "unknown"),
                        "model": artifact.metadata.get("model", "unknown"),
                        "grid_id": sheet.id,
                        "reference_file": rel_image,
                        "reference_metadata": rel_metadata,
                        "reference_sha256": processed.source_sha256,
                        "reference_size": [processed.source_width, processed.source_height],
                        "prompt": sheet.prompt,
                    },
                    "grid": {
                        "sheet_id": sheet.id,
                        "cell_index": processed.cell_index,
                        "row": processed.cell_row,
                        "column": processed.cell_column,
                        "cell_box": list(processed.cell_box),
                        "subject_box": list(processed.subject_box),
                        "cell_width": processed.cell_box[2] - processed.cell_box[0],
                        "cell_height": processed.cell_box[3] - processed.cell_box[1],
                    },
                    "processing": {
                        "method": "equal-grid-slice+alpha-clean+median-cut+outline",
                        "background_mode": processed.background_mode,
                        "final_size": sheet.final_size,
                        "logical_size": processed.logical_width,
                        "palette_colors_target": sheet.palette_colors,
                        "add_outline": sheet.add_outline,
                        "outline_hex": sheet.outline_hex,
                        "margin_ratio": sheet.margin_ratio,
                        "alpha_threshold": processed.alpha_threshold,
                        "logical_alpha_cutoff": processed.logical_alpha_cutoff,
                        "removed_components": processed.removed_components,
                    },
                }
            )

    reference_preview = references_out / "contact-sheet.png"
    build_grid_reference_preview(reference_preview, copied_artifacts)

    from . import __version__

    providers = sorted(
        {
            str(record.get("provider", "unknown"))
            for record in sheet_records
        }
    )
    models = sorted(
        {
            str(record.get("model", "unknown"))
            for record in sheet_records
        }
    )
    final_sizes = sorted({sheet.final_size for sheet in all_sheets})
    manifest: dict[str, Any] = {
        "schema_version": 3,
        "generator": {
            "name": "Pixel Forge",
            "version": __version__,
            "mode": "model-3x3-grid-to-pixel-pack",
            "dependency": "Pillow + NumPy + Requests",
        },
        "size_policy": {
            "min_width": MIN_SIZE,
            "max_width": MAX_SIZE,
            "min_height": MIN_SIZE,
            "max_height": MAX_SIZE,
            "note": "每张九宫格可配置 16×16 至 64×64 的正方形像素输出",
        },
        "source": {
            "provider": providers[0] if len(providers) == 1 else providers,
            "providers": providers,
            "model": models[0] if len(models) == 1 else models,
            "models": models,
            "generation": {
                "per_reference_requests": True,
                "requests": {
                    record["id"]: record.get("request", {})
                    for record in sheet_records
                },
            },
            "grid_layout": {
                "columns": GRID_COLUMNS,
                "rows": GRID_ROWS,
                "cells_per_reference": GRID_CELL_COUNT,
                "reference_calls": len(sheet_records),
                "items": len(asset_records),
                "final_sizes": final_sizes,
            },
            "reference_count": len(sheet_records),
            "references": sheet_records,
            "contact_sheet": reference_preview.relative_to(output).as_posix(),
        },
        "totals": {
            "assets": len(asset_records),
            "references": len(sheet_records),
            "grid_sheets": len(sheet_records),
            "by_category": {
                key: by_category[key] for key in CATEGORY_LABELS
            },
        },
        "assets": asset_records,
        "sheets": {},
        "preview": {},
    }
    build_sheets_and_preview(output, processed_assets, manifest)
    manifest_path = output / "manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return manifest


__all__ = [
    "GridReferenceArtifact",
    "build_grid_pack",
    "build_grid_reference_preview",
    "generate_grid_references",
    "grid_reference_path",
]

