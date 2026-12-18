"""可变宫格生图参考与 16×16 至 64×64 像素素材库构建。"""

from __future__ import annotations

import json
import shutil
import tempfile
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw

from .catalog import (
    AssetSpec,
    category_label_for,
    resolve_category_colors,
    resolve_category_labels,
)
from .generator import (
    MAX_SIZE,
    MIN_SIZE,
    _sha256_file,
    _validate_output_directory_path,
    inspect_image,
    verify_pack,
)
from .grid_catalog import (
    DEFAULT_COLUMNS,
    DEFAULT_ROWS,
    GRID_SHEETS,
    GridSheetSpec,
    effective_grid_prompt,
    grid_quality_warnings,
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
    """一张宫格参考图及其元数据。"""

    sheet: GridSheetSpec
    image_path: Path
    metadata_path: Path
    metadata: dict[str, Any]
    generated: bool
    background_mode: str


@dataclass(frozen=True)
class _ReferencePreviewRecord:
    """参考图总览所需的统一记录，可来自新生成或已有素材库。"""

    id: str
    name: str
    image_path: Path
    width: Any
    height: Any
    background_mode: str
    columns: int = DEFAULT_COLUMNS
    rows: int = DEFAULT_ROWS
    content_mode: str = "sprite"
    style_label: str = ""


@dataclass(frozen=True)
class _GridRenderedAsset:
    """供图集、总览图和浏览器复用的最小素材视图。"""

    spec: AssetSpec
    image: Image.Image
    logical_width: int
    logical_height: int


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
        raise FileNotFoundError(f"缺少宫格参考图：{image_path}")
    if not metadata_path.is_file():
        raise FileNotFoundError(f"缺少宫格元数据：{metadata_path}")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取宫格元数据：{metadata_path}：{exc}") from exc
    if not isinstance(metadata, dict):
        raise ValueError(f"宫格元数据顶层不是对象：{metadata_path}")
    recorded_prompt = metadata.get("prompt")
    accepted_prompts = {
        sheet.prompt.strip(),
        effective_grid_prompt(sheet).strip(),
    }
    if (
        isinstance(recorded_prompt, str)
        and recorded_prompt.strip() not in accepted_prompts
    ):
        raise ValueError(
            f"宫格 {sheet.id} 的已有元数据提示词与当前计划不一致：{metadata_path}。"
            "统一参考图目录中请使用新的宫格 ID；确认覆盖时使用 --refresh，"
            "需要隔离时指定不同的 --refs-dir。"
        )
    try:
        with Image.open(image_path) as image:
            image.verify()
        with Image.open(image_path) as image:
            if image.mode != "RGBA":
                raise ValueError(f"宫格参考图不是 RGBA：{image_path}")
            histogram = image.getchannel("A").histogram()
            transparent_ratio = sum(histogram[:40]) / max(1, sum(histogram))
    except OSError as exc:
        raise ValueError(f"宫格参考图损坏：{image_path}：{exc}") from exc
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
        raise ValueError(f"未知宫格 ID：{', '.join(unknown)}")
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
    """每张宫格参考图只发一次请求；已有文件默认复用。"""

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
                progress(
                    f"复用参考图：{sheet.name}（{sheet.id}，{sheet.layout_label}）"
                )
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
                effective_grid_prompt(sheet),
                staging_path,
                size=sheet.reference_size,
            )
            staging_path.replace(image_path)
            staging_metadata.replace(image_path.with_suffix(".json"))
        finally:
            staging_path.unlink(missing_ok=True)
            staging_metadata.unlink(missing_ok=True)
        return _load_artifact(sheet, image_path, generated=True)

    errors: list[str] = []
    if pending:
        if progress:
            for sheet in pending:
                for warning in grid_quality_warnings(sheet):
                    progress(f"提示：{sheet.id}：{warning}")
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
                        f"{artifact.metadata.get('elapsed_seconds', '?')} 秒  "
                        f"{sheet.layout_label} / {sheet.mode_label}"
                    )

    if errors:
        raise ImageGenerationError("宫格参考图生成失败：\n" + "\n".join(errors))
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
    artifacts: list[_ReferencePreviewRecord],
) -> None:
    """生成统一素材库中全部模型宫格参考图的并排验收图。"""

    margin = 40
    gap = 24
    card_width = 560
    preview_height = 560
    card_height = 650
    columns = min(2, max(1, len(artifacts)))
    rows = max(1, (len(artifacts) + columns - 1) // columns)
    width = margin * 2 + columns * card_width + (columns - 1) * gap
    height = 118 + rows * card_height + max(0, rows - 1) * gap + margin
    canvas = Image.new("RGB", (width, height), CONTACT_BG)
    draw = ImageDraw.Draw(canvas)
    title_font = _load_font(28, bold=True)
    subtitle_font = _load_font(13)
    name_font = _load_font(17, bold=True)
    meta_font = _load_font(11)
    draw.text((margin, 24), "MODEL GRID REFERENCES", fill=CONTACT_TEXT, font=_load_font(12, bold=True))
    draw.text((margin, 44), "像素图宫格参考总览", fill=CONTACT_TEXT, font=title_font)
    draw.text(
        (margin, 84),
        f"{len(artifacts)} 张参考图 · 可变宫格（1×1 至 6×6） · "
        "sprite / scene / tile · RGBA PNG",
        fill=CONTACT_MUTED,
        font=subtitle_font,
    )
    for index, artifact in enumerate(artifacts):
        column = index % columns
        row = index // columns
        left = margin + column * (card_width + gap)
        top = 118 + row * (card_height + gap)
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
        draw.text((left + 14, top + preview_height + 16), artifact.name, fill=CONTACT_TEXT, font=name_font)
        meta = (
            f"{artifact.width or '?'}×{artifact.height or '?'}  "
            f"{artifact.id}  {artifact.columns} 列 × {artifact.rows} 行  "
            f"{artifact.content_mode}"
        )
        draw.text((left + 14, top + preview_height + 46), meta, fill=CONTACT_MUTED, font=meta_font)
        background_note = (
            "原生透明 RGBA"
            if artifact.background_mode == "alpha"
            else (
                "不透明纯色底：边界连通移除"
                if artifact.background_mode == "border-key"
                else "scene/tile：保留完整单元格"
            )
        )
        if artifact.style_label:
            background_note += f"  ·  {artifact.style_label}"
        draw.text((left + 14, top + preview_height + 66), background_note, fill=CONTACT_MUTED, font=meta_font)
    canvas.save(destination, format="PNG", optimize=True)


_GRID_PACK_MODE = "model-grid-to-pixel-pack"
_LEGACY_GRID_PACK_MODES = {
    "model-3x3-grid-to-pixel-pack",
    _GRID_PACK_MODE,
}


def _safe_pack_path(root: Path, relative: str) -> Path:
    """解析清单中的相对路径，并拒绝越出素材包目录的路径。"""

    if not isinstance(relative, str) or not relative.strip():
        raise ValueError("素材清单包含空文件路径")
    resolved_root = root.resolve()
    candidate = (root / relative).resolve()
    if candidate != resolved_root and resolved_root not in candidate.parents:
        raise ValueError(f"素材清单包含越界路径：{relative}")
    return candidate


def _load_existing_grid_library(output: Path) -> dict[str, Any] | None:
    if not output.exists():
        return None
    if not output.is_dir():
        raise ValueError(f"输出路径不是目录：{output}")
    if not any(output.iterdir()):
        return None
    result = verify_pack(output)
    if not result.ok:
        details = "\n".join(f"- {error}" for error in result.errors[:8])
        raise ValueError(
            f"已有素材库未通过校验：{output}\n{details}\n"
            "请先修复、指定新的 --out，或明确使用 --reset 重新建立素材库。"
        )
    manifest_path = output / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取已有素材库清单：{manifest_path}：{exc}") from exc
    mode = manifest.get("generator", {}).get("mode")
    if mode not in _LEGACY_GRID_PACK_MODES:
        raise ValueError(
            f"已有输出不是宫格统一素材库（mode={mode!r}）：{output}。"
            "请指定其他 --out，或使用 --reset 重新建立。"
        )
    return manifest


def _commit_staged_output(staging: Path, output: Path) -> None:
    """用完整构建好的暂存目录替换目标库，失败时恢复旧库。"""

    backup: Path | None = None
    if output.exists():
        backup = output.parent / f".{output.name}.backup-{uuid.uuid4().hex}"
        output.replace(backup)
    try:
        staging.replace(output)
    except Exception:
        if backup is not None and backup.exists() and not output.exists():
            backup.replace(output)
        raise
    else:
        if backup is not None and backup.exists():
            shutil.rmtree(backup, ignore_errors=True)


def _unlink_pack_file(root: Path, record: dict[str, Any], key: str) -> None:
    relative = record.get(key)
    if isinstance(relative, str) and relative:
        target = _safe_pack_path(root, relative)
        if target.is_file():
            target.unlink()


def _existing_rendered_asset(output: Path, record: dict[str, Any]) -> _GridRenderedAsset:
    relative = record.get("file")
    if not isinstance(relative, str) or not relative:
        raise ValueError(f"已有素材缺少文件路径：{record.get('id', '未知素材')}")
    path = _safe_pack_path(output, relative)
    with Image.open(path) as opened:
        image = opened.convert("RGBA").copy()
    spec = AssetSpec(
        id=str(record["id"]),
        name=str(record.get("name") or record["id"]),
        english_name=str(record.get("english_name") or record["id"]),
        category=str(record["category"]),
        archetype=str(record.get("archetype") or "grid"),
        theme=str(record.get("theme") or "grid"),
        scale=max(1, int(record.get("scale") or 1)),
        description=str(record.get("description") or ""),
        tags=tuple(str(tag) for tag in record.get("tags") or ()),
        sparkles=max(0, int(record.get("sparkles") or 0)),
    )
    return _GridRenderedAsset(
        spec=spec,
        image=image,
        logical_width=int(record.get("logical_width") or image.width),
        logical_height=int(record.get("logical_height") or image.height),
    )


def _reference_preview_from_manifest(
    output: Path,
    record: dict[str, Any],
) -> _ReferencePreviewRecord:
    relative = record.get("file")
    if not isinstance(relative, str) or not relative:
        raise ValueError(f"已有参考图缺少文件路径：{record.get('id', '未知宫格')}")
    grid = record.get("grid") if isinstance(record.get("grid"), dict) else {}
    return _ReferencePreviewRecord(
        id=str(record["id"]),
        name=str(record.get("name") or record["id"]),
        image_path=_safe_pack_path(output, relative),
        width=record.get("width"),
        height=record.get("height"),
        background_mode=str(record.get("background_mode") or "alpha"),
        columns=int(grid.get("columns") or DEFAULT_COLUMNS),
        rows=int(grid.get("rows") or DEFAULT_ROWS),
        content_mode=str(record.get("content_mode") or "sprite"),
        style_label=str(record.get("style_label") or ""),
    )


def _reference_preview_from_artifact(
    artifact: GridReferenceArtifact,
    copied_image: Path,
) -> _ReferencePreviewRecord:
    image_meta = artifact.metadata.get("image", {})
    return _ReferencePreviewRecord(
        id=artifact.sheet.id,
        name=artifact.sheet.name,
        image_path=copied_image,
        width=image_meta.get("width"),
        height=image_meta.get("height"),
        background_mode=(
            "opaque-cell"
            if artifact.sheet.content_mode != "sprite"
            else artifact.background_mode
        ),
        columns=artifact.sheet.columns,
        rows=artifact.sheet.rows,
        content_mode=artifact.sheet.content_mode,
        style_label=artifact.sheet.style_label,
    )


def build_grid_pack(
    refs_dir: str | Path,
    out_dir: str | Path,
    *,
    sheets: tuple[GridSheetSpec, ...] | None = None,
    force: bool = False,
    reset: bool = False,
) -> dict[str, Any]:
    """增量更新项目级统一宫格素材库并重建唯一的离线浏览器。

    同一 sheet ID 会替换它声明的全部素材（最多 36 件），其他 sheet 保持不动。显式设置
    ``reset=True`` 才会清空目标库后仅生成当前计划；``force`` 为旧版参数兼容保留，
    在统一库模式下不再删除无关素材。
    """

    _ = force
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
            "宫格参考图不完整，请先执行 grid-generate：\n" + "\n".join(missing)
        )

    output = Path(out_dir)
    _validate_output_directory_path(output)
    existing_manifest = None if reset else _load_existing_grid_library(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(
        tempfile.mkdtemp(
            prefix=f".{output.name}.staging-",
            dir=output.parent,
        )
    )
    try:
        if existing_manifest is not None:
            shutil.copytree(output, staging, dirs_exist_ok=True)

        existing_assets: list[dict[str, Any]] = []
        existing_refs: list[dict[str, Any]] = []
        if existing_manifest is not None:
            raw_assets = existing_manifest.get("assets")
            raw_refs = existing_manifest.get("source", {}).get("references")
            if not isinstance(raw_assets, list) or not isinstance(raw_refs, list):
                raise ValueError("已有统一素材库清单缺少 assets 或 references 数组")
            existing_assets = raw_assets
            existing_refs = raw_refs

        selected_sheet_ids = {sheet.id for sheet in all_sheets}
        existing_sheet_by_asset: dict[str, str] = {}
        for record in existing_assets:
            grid = record.get("grid")
            sheet_id = grid.get("sheet_id") if isinstance(grid, dict) else None
            if not isinstance(sheet_id, str) or not sheet_id:
                raise ValueError(
                    f"已有素材缺少宫格来源：{record.get('id', '未知素材')}"
                )
            existing_sheet_by_asset[str(record.get("id"))] = sheet_id

        preserved_assets = [
            record
            for record in existing_assets
            if existing_sheet_by_asset[str(record.get("id"))] not in selected_sheet_ids
        ]
        preserved_refs = [
            record
            for record in existing_refs
            if record.get("id") not in selected_sheet_ids
        ]
        preserved_item_ids = {str(record.get("id")) for record in preserved_assets}
        incoming_item_ids = {
            item.id for sheet in all_sheets for item in sheet.items
        }
        collisions = sorted(preserved_item_ids & incoming_item_ids)
        if collisions:
            raise ValueError(
                "统一素材库中存在重复素材 ID："
                + ", ".join(collisions)
                + "。请使用唯一 ID，或明确指定独立 --out / 使用 --reset。"
            )

        replaced_assets = [
            record
            for record in existing_assets
            if existing_sheet_by_asset[str(record.get("id"))] in selected_sheet_ids
        ]
        replaced_refs = [
            record
            for record in existing_refs
            if record.get("id") in selected_sheet_ids
        ]
        for record in replaced_assets:
            _unlink_pack_file(staging, record, "file")
        for record in replaced_refs:
            _unlink_pack_file(staging, record, "file")
            _unlink_pack_file(staging, record, "metadata_file")

        sprites_dir = staging / "sprites"
        references_out = staging / "references"
        grids_out = references_out / "grids"
        sprites_dir.mkdir(parents=True, exist_ok=True)
        grids_out.mkdir(parents=True, exist_ok=True)

        new_processed_by_id: dict[str, ProcessedGridAsset] = {}
        new_asset_records: list[dict[str, Any]] = []
        new_sheet_records: list[dict[str, Any]] = []
        preview_records = [
            _reference_preview_from_manifest(staging, record)
            for record in preserved_refs
        ]

        for artifact in source_artifacts:
            sheet = artifact.sheet
            sheet_category_labels = sheet.category_label_map()
            effective_prompt = effective_grid_prompt(sheet)
            copied_image = grids_out / artifact.image_path.name
            copied_metadata = grids_out / artifact.metadata_path.name
            shutil.copy2(artifact.image_path, copied_image)
            shutil.copy2(artifact.metadata_path, copied_metadata)
            preview_records.append(
                _reference_preview_from_artifact(artifact, copied_image)
            )
            rel_image = copied_image.relative_to(staging).as_posix()
            rel_metadata = copied_metadata.relative_to(staging).as_posix()
            image_meta = artifact.metadata.get("image", {})
            new_sheet_records.append(
                {
                    "id": sheet.id,
                    "name": sheet.name,
                    "english_name": sheet.english_name,
                    "description": sheet.description,
                    "prompt": sheet.prompt,
                    "effective_prompt": effective_prompt,
                    "category_labels": sheet_category_labels,
                    "append_prompt_suffix": sheet.append_prompt_suffix,
                    "columns": sheet.columns,
                    "rows": sheet.rows,
                    "content_mode": sheet.content_mode,
                    "mode_label": sheet.mode_label,
                    "style_preset": sheet.style_preset,
                    "style_label": sheet.style_label,
                    "final_size": sheet.final_size,
                    "logical_size": sheet.logical_size_value,
                    "reference_size": sheet.reference_size,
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
                        "columns": sheet.columns,
                        "rows": sheet.rows,
                        "cell_count": sheet.cell_count,
                        "content_mode": sheet.content_mode,
                        "item_map": [
                            {
                                "cell_index": item.cell_index,
                                "row": sheet.position(item.cell_index)[0],
                                "column": sheet.position(item.cell_index)[1],
                                "item_id": item.id,
                                "name": item.name,
                                "category": item.category,
                                "category_label": category_label_for(
                                    item.category,
                                    sheet_category_labels,
                                ),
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
                new_processed_by_id[item.id] = processed
                category_dir = sprites_dir / item.category
                category_dir.mkdir(parents=True, exist_ok=True)
                relative_path = Path("sprites") / item.category / f"{item.id}.png"
                target = staging / relative_path
                processed.image.save(target, format="PNG", optimize=True)
                info = inspect_image(processed.image)
                new_asset_records.append(
                    {
                        "id": item.id,
                        "name": item.name,
                        "english_name": item.english_name,
                        "category": item.category,
                        "category_label": category_label_for(
                            item.category,
                            sheet_category_labels,
                        ),
                        "archetype": item.archetype,
                        "theme": sheet.style_preset or sheet.content_mode,
                        "theme_label": (
                            sheet.style_label
                            if sheet.style_preset
                            else sheet.mode_label
                        ),
                        "variant": f"{sheet.content_mode}_grid{sheet.final_size}",
                        "scale": sheet.pixel_scale,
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
                        "transparent_background": sheet.content_mode == "sprite",
                        "alpha_values": info["alpha_values"],
                        "bbox": info["bbox"],
                        "palette_count": info["palette_count"],
                        "colors": info["colors"],
                        "source": {
                            "kind": "model-grid",
                            "provider": artifact.metadata.get("provider", "unknown"),
                            "adapter": artifact.metadata.get("adapter", "unknown"),
                            "model": artifact.metadata.get("model", "unknown"),
                            "grid_id": sheet.id,
                            "reference_file": rel_image,
                            "reference_metadata": rel_metadata,
                            "reference_sha256": processed.source_sha256,
                            "reference_size": [
                                processed.source_width,
                                processed.source_height,
                            ],
                            "prompt": sheet.prompt,
                            "effective_prompt": effective_prompt,
                        },
                        "grid": {
                            "sheet_id": sheet.id,
                            "columns": sheet.columns,
                            "rows": sheet.rows,
                            "cell_count": sheet.cell_count,
                            "content_mode": sheet.content_mode,
                            "cell_index": processed.cell_index,
                            "row": processed.cell_row,
                            "column": processed.cell_column,
                            "cell_box": list(processed.cell_box),
                            "subject_box": list(processed.subject_box),
                            "cell_width": processed.cell_box[2] - processed.cell_box[0],
                            "cell_height": processed.cell_box[3] - processed.cell_box[1],
                        },
                        "processing": {
                            "method": (
                                "equal-grid-slice+alpha-clean+median-cut+outline"
                                if sheet.content_mode == "sprite"
                                else "equal-grid-slice+full-cell+median-cut"
                            ),
                            "background_mode": processed.background_mode,
                            "content_mode": sheet.content_mode,
                            "style_preset": sheet.style_preset,
                            "final_size": sheet.final_size,
                            "logical_size": processed.logical_width,
                            "pixel_scale": sheet.pixel_scale,
                            "tileable": sheet.content_mode == "tile",
                            "palette_colors_target": sheet.palette_colors,
                            "add_outline": (
                                sheet.add_outline
                                if sheet.content_mode == "sprite"
                                else False
                            ),
                            "outline_hex": sheet.outline_hex,
                            "margin_ratio": sheet.margin_ratio,
                            "alpha_threshold": processed.alpha_threshold,
                            "logical_alpha_cutoff": processed.logical_alpha_cutoff,
                            "removed_components": processed.removed_components,
                        },
                    }
                )

        reference_preview = references_out / "contact-sheet.png"
        build_grid_reference_preview(reference_preview, preview_records)

        existing_ref_by_id = {
            str(record.get("id")): record for record in existing_refs
        }
        preserved_ref_by_id = {
            str(record.get("id")): record for record in preserved_refs
        }
        new_ref_by_id = {
            str(record.get("id")): record for record in new_sheet_records
        }
        existing_assets_by_sheet: dict[str, list[dict[str, Any]]] = {}
        for record in preserved_assets:
            sheet_id = existing_sheet_by_asset[str(record.get("id"))]
            existing_assets_by_sheet.setdefault(sheet_id, []).append(record)
        new_assets_by_sheet: dict[str, list[dict[str, Any]]] = {
            sheet_id: [] for sheet_id in new_ref_by_id
        }
        for record in new_asset_records:
            new_assets_by_sheet[str(record["grid"]["sheet_id"])].append(record)

        ordered_sheet_ids: list[str] = []
        for record in existing_refs:
            sheet_id = str(record.get("id"))
            if (
                sheet_id in preserved_ref_by_id or sheet_id in new_ref_by_id
            ) and sheet_id not in ordered_sheet_ids:
                ordered_sheet_ids.append(sheet_id)
        for record in new_sheet_records:
            sheet_id = str(record.get("id"))
            if sheet_id not in ordered_sheet_ids:
                ordered_sheet_ids.append(sheet_id)

        sheet_records: list[dict[str, Any]] = []
        asset_records: list[dict[str, Any]] = []
        for sheet_id in ordered_sheet_ids:
            if sheet_id in new_ref_by_id:
                sheet_records.append(new_ref_by_id[sheet_id])
                asset_records.extend(new_assets_by_sheet.get(sheet_id, []))
            else:
                sheet_records.append(
                    preserved_ref_by_id.get(sheet_id)
                    or existing_ref_by_id[sheet_id]
                )
                asset_records.extend(existing_assets_by_sheet.get(sheet_id, []))
        by_category = Counter(record["category"] for record in asset_records)
        observed_categories: list[str] = []
        for record in asset_records:
            category = str(record["category"])
            if category not in observed_categories:
                observed_categories.append(category)
        declared_category_labels: dict[str, str] = {}
        if existing_manifest is not None:
            raw_existing_labels = existing_manifest.get("category_labels")
            if isinstance(raw_existing_labels, dict):
                declared_category_labels.update(
                    {
                        str(key): str(value)
                        for key, value in raw_existing_labels.items()
                        if isinstance(value, str) and value.strip()
                    }
                )
        for sheet in all_sheets:
            declared_category_labels.update(sheet.category_label_map())
        category_labels = resolve_category_labels(
            observed_categories,
            declared_category_labels,
        )
        for record in asset_records:
            record["category_label"] = category_labels[str(record["category"])]
        existing_category_colors = (
            existing_manifest.get("category_colors")
            if existing_manifest is not None
            else None
        )
        category_colors = resolve_category_colors(
            tuple(category_labels),
            existing_category_colors
            if isinstance(existing_category_colors, dict)
            else None,
        )

        from . import __version__

        providers = sorted(
            {str(record.get("provider", "unknown")) for record in sheet_records}
        )
        models = sorted(
            {str(record.get("model", "unknown")) for record in sheet_records}
        )
        final_sizes_set: set[int] = set()
        for record in asset_records:
            processing = record.get("processing", {})
            candidate = processing.get("final_size") or record.get("width")
            if isinstance(candidate, int):
                final_sizes_set.add(candidate)
        final_sizes = sorted(final_sizes_set)
        logical_sizes_set: set[int] = set()
        for record in asset_records:
            processing = record.get("processing", {})
            candidate = processing.get("logical_size") or record.get("logical_width")
            if isinstance(candidate, int):
                logical_sizes_set.add(candidate)
        layout_counts: Counter[str] = Counter()
        mode_counts: Counter[str] = Counter()
        reference_sizes: set[str] = set()
        for record in sheet_records:
            grid = record.get("grid") if isinstance(record.get("grid"), dict) else {}
            columns = int(grid.get("columns") or record.get("columns") or DEFAULT_COLUMNS)
            rows = int(grid.get("rows") or record.get("rows") or DEFAULT_ROWS)
            layout_counts[f"{columns}×{rows}"] += 1
            mode_counts[str(record.get("content_mode") or grid.get("content_mode") or "sprite")] += 1
            reference_sizes.add(str(record.get("reference_size") or "1K"))
        manifest: dict[str, Any] = {
            "schema_version": 4,
            "generator": {
                "name": "Pixel Forge",
                "version": __version__,
                "mode": _GRID_PACK_MODE,
                "dependency": "Pillow + NumPy + Requests",
            },
            "size_policy": {
                "min_width": MIN_SIZE,
                "max_width": MAX_SIZE,
                "min_height": MIN_SIZE,
                "max_height": MAX_SIZE,
                "note": "每张宫格可配置 16×16 至 64×64 的正方形像素输出与可整除的逻辑网格",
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
                    "layouts": dict(sorted(layout_counts.items())),
                    "reference_calls": len(sheet_records),
                    "items": len(asset_records),
                    "final_sizes": final_sizes,
                    "logical_sizes": sorted(logical_sizes_set),
                    "content_modes": dict(sorted(mode_counts.items())),
                    "reference_sizes": sorted(reference_sizes),
                },
                "reference_count": len(sheet_records),
                "references": sheet_records,
                "contact_sheet": reference_preview.relative_to(staging).as_posix(),
            },
            "category_labels": category_labels,
            "category_colors": category_colors,
            "totals": {
                "assets": len(asset_records),
                "references": len(sheet_records),
                "grid_sheets": len(sheet_records),
                "by_category": {
                    key: by_category.get(key, 0)
                    for key in category_labels
                },
            },
            "assets": asset_records,
            "sheets": {},
            "preview": {},
        }
        rendered_assets = [
            new_processed_by_id.get(record["id"])
            or _existing_rendered_asset(staging, record)
            for record in asset_records
        ]
        build_sheets_and_preview(staging, rendered_assets, manifest)
        manifest_path = staging / "manifest.json"
        manifest_path.write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        staged_result = verify_pack(staging)
        if not staged_result.ok:
            details = "\n".join(
                f"- {error}" for error in staged_result.errors[:8]
            )
            raise ValueError(f"统一素材库暂存目录校验失败：\n{details}")
        _commit_staged_output(staging, output)
        return manifest
    finally:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)


__all__ = [
    "GridReferenceArtifact",
    "build_grid_pack",
    "build_grid_reference_preview",
    "generate_grid_references",
    "grid_reference_path",
]

