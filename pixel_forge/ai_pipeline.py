"""Seedream 参考图生成、代码后处理与 AI 素材包构建。"""

from __future__ import annotations

import json
import os
import shutil
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from PIL import Image, ImageDraw

from .ai_catalog import (
    AI_CATALOG,
    AIReferenceSpec,
    validate_ai_catalog,
)
from .ai_processor import ProcessedAIAsset, process_variant
from .ark_client import (
    DEFAULT_ARK_ENDPOINT,
    DEFAULT_ARK_MODEL,
    ArkAPIError,
    ArkImageClient,
)
from .catalog import (
    CATEGORY_LABELS,
    resolve_category_colors,
    resolve_category_labels,
)
from .generator import (
    MAX_SIZE,
    MIN_SIZE,
    _prepare_output_directory,
    _sha256_file,
    inspect_image,
)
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
class ReferenceArtifact:
    """一张已生成的模型参考图及其元数据。"""

    reference: AIReferenceSpec
    image_path: Path
    metadata_path: Path
    metadata: dict[str, Any]
    generated: bool


def reference_path(refs_dir: str | Path, reference: AIReferenceSpec) -> Path:
    """返回指定参考图的标准存放路径。"""

    return Path(refs_dir) / reference.category / f"{reference.id}.png"


def _load_reference_artifact(
    reference: AIReferenceSpec,
    image_path: Path,
    *,
    generated: bool,
) -> ReferenceArtifact:
    metadata_path = image_path.with_suffix(".json")
    if not image_path.is_file():
        raise FileNotFoundError(f"缺少参考图：{image_path}")
    if not metadata_path.is_file():
        raise FileNotFoundError(f"缺少参考图元数据：{metadata_path}")
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"无法读取参考图元数据：{metadata_path}：{exc}") from exc
    try:
        with Image.open(image_path) as image:
            image.verify()
    except OSError as exc:
        raise ValueError(f"参考图损坏：{image_path}：{exc}") from exc
    return ReferenceArtifact(
        reference=reference,
        image_path=image_path,
        metadata_path=metadata_path,
        metadata=metadata,
        generated=generated,
    )


def _select_references(only: set[str] | None) -> tuple[AIReferenceSpec, ...]:
    if not only:
        return AI_CATALOG
    known = {reference.id for reference in AI_CATALOG}
    unknown = sorted(only - known)
    if unknown:
        raise ValueError(f"未知参考图 ID：{', '.join(unknown)}")
    return tuple(reference for reference in AI_CATALOG if reference.id in only)


def generate_references(
    refs_dir: str | Path,
    *,
    only: set[str] | None = None,
    workers: int = 3,
    refresh: bool = False,
    progress: ProgressCallback | None = None,
) -> list[ReferenceArtifact]:
    """调用 Ark 生成缺失参考图；已有文件默认复用，避免重复计费。"""

    validate_ai_catalog()
    selected = _select_references(only)
    root = Path(refs_dir)
    artifacts: list[ReferenceArtifact] = []
    pending: list[AIReferenceSpec] = []

    for reference in selected:
        image_path = reference_path(root, reference)
        metadata_path = image_path.with_suffix(".json")
        if not refresh and image_path.is_file() and metadata_path.is_file():
            artifact = _load_reference_artifact(reference, image_path, generated=False)
            artifacts.append(artifact)
            if progress:
                progress(f"复用参考图：{reference.name}（{reference.id}）")
        else:
            pending.append(reference)

    if pending and not os.environ.get("ARK_API_KEY", "").strip():
        raise ArkAPIError("生成参考图前请先设置环境变量 ARK_API_KEY。")

    def generate_one(reference: AIReferenceSpec) -> ReferenceArtifact:
        image_path = reference_path(root, reference)
        image_path.parent.mkdir(parents=True, exist_ok=True)
        staging_path = image_path.with_name(f"{image_path.stem}.next.png")
        staging_metadata = staging_path.with_suffix(".json")
        staging_path.unlink(missing_ok=True)
        staging_metadata.unlink(missing_ok=True)
        try:
            ArkImageClient().generate(
                reference.prompt,
                staging_path,
                size="2K",
                response_format="url",
                output_format="png",
                background="transparent",
                watermark=False,
            )
            # 请求与下载均成功后再替换旧文件，避免刷新失败时丢失已有参考图。
            staging_path.replace(image_path)
            staging_metadata.replace(image_path.with_suffix(".json"))
        finally:
            staging_path.unlink(missing_ok=True)
            staging_metadata.unlink(missing_ok=True)
        return _load_reference_artifact(reference, image_path, generated=True)

    errors: list[str] = []
    if pending:
        bounded_workers = max(1, min(4, workers))
        with ThreadPoolExecutor(max_workers=bounded_workers) as executor:
            futures = {executor.submit(generate_one, ref): ref for ref in pending}
            for future in as_completed(futures):
                reference = futures[future]
                try:
                    artifact = future.result()
                except Exception as exc:  # noqa: BLE001 - 汇总所有单张失败后统一报告
                    errors.append(f"{reference.id}：{exc}")
                    if progress:
                        progress(f"生成失败：{reference.name}（{reference.id}）")
                    continue
                artifacts.append(artifact)
                if progress:
                    metadata_image = artifact.metadata.get("image", {})
                    progress(
                        f"生成完成：{reference.name}  "
                        f"{metadata_image.get('width')}×{metadata_image.get('height')}  "
                        f"{artifact.metadata.get('elapsed_seconds', '?')} 秒"
                    )

    if errors:
        raise ArkAPIError("部分参考图生成失败：\n" + "\n".join(errors))

    order = {reference.id: index for index, reference in enumerate(AI_CATALOG)}
    artifacts.sort(key=lambda item: order[item.reference.id])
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


def build_reference_contact_sheet(
    destination: Path,
    artifacts: list[ReferenceArtifact],
) -> None:
    """把模型原始参考图汇总为 5 列总览，方便人工检查提示词效果。"""

    columns = 5
    gap = 16
    margin = 44
    cell_width = 296
    image_height = 286
    cell_height = image_height + 62
    rows = (len(artifacts) + columns - 1) // columns
    width = margin * 2 + columns * cell_width + (columns - 1) * gap
    height = 116 + rows * cell_height + max(0, rows - 1) * gap + margin
    canvas = Image.new("RGB", (width, height), CONTACT_BG)
    draw = ImageDraw.Draw(canvas)
    title_font = _load_font(28, bold=True)
    subtitle_font = _load_font(13)
    name_font = _load_font(15, bold=True)
    meta_font = _load_font(11)
    draw.text((margin, 26), "SEEDREAM REFERENCES", fill=CONTACT_TEXT, font=_load_font(12, bold=True))
    draw.text((margin, 46), "模型参考图", fill=CONTACT_TEXT, font=title_font)
    subtitle = (
        f"{len(artifacts)} 张原生透明 RGBA 参考图  ·  {DEFAULT_ARK_MODEL}  ·  "
        "供代码进一步像素化"
    )
    draw.text((margin, 86), subtitle, fill=CONTACT_MUTED, font=subtitle_font)

    for index, artifact in enumerate(artifacts):
        column = index % columns
        row = index // columns
        left = margin + column * (cell_width + gap)
        top = 116 + row * (cell_height + gap)
        right = left + cell_width
        bottom = top + cell_height
        draw.rounded_rectangle(
            (left, top, right, bottom),
            radius=8,
            fill="#1f1e1a",
            outline=CONTACT_LINE,
            width=1,
        )
        preview_box = (left + 7, top + 7, right - 7, top + image_height)
        _draw_checker(draw, preview_box, size=10)
        draw.rectangle(preview_box, outline=CONTACT_LINE, width=1)
        with Image.open(artifact.image_path) as opened:
            image = opened.convert("RGBA")
        scale = min((cell_width - 32) / image.width, (image_height - 24) / image.height)
        preview_size = (
            max(1, int(round(image.width * scale))),
            max(1, int(round(image.height * scale))),
        )
        preview = image.resize(preview_size, Image.Resampling.LANCZOS)
        px = left + (cell_width - preview.width) // 2
        py = top + 7 + (image_height - 7 - preview.height) // 2
        canvas.paste(preview, (px, py), preview)
        draw.text((left + 12, top + image_height + 9), artifact.reference.name, fill=CONTACT_TEXT, font=name_font)
        metadata_image = artifact.metadata.get("image", {})
        meta = (
            f"{metadata_image.get('width', '?')}×{metadata_image.get('height', '?')}  "
            f"{artifact.reference.id}"
        )
        draw.text((left + 12, top + image_height + 35), meta, fill=CONTACT_MUTED, font=meta_font)
    canvas.save(destination, format="PNG", optimize=True)


def build_ai_pack(
    refs_dir: str | Path,
    out_dir: str | Path,
    *,
    force: bool = False,
    only: set[str] | None = None,
) -> dict[str, Any]:
    """把已存在的参考图处理为完整素材包，不发起任何网络请求。"""

    validate_ai_catalog()
    selected = _select_references(only)
    reference_root = Path(refs_dir)
    source_artifacts: list[ReferenceArtifact] = []
    missing: list[str] = []
    for reference in selected:
        image_path = reference_path(reference_root, reference)
        try:
            source_artifacts.append(
                _load_reference_artifact(reference, image_path, generated=False)
            )
        except (FileNotFoundError, ValueError) as exc:
            missing.append(f"{reference.id}：{exc}")
    if missing:
        raise FileNotFoundError(
            "参考图不完整，请先执行 ai-generate 或 ai-build：\n" + "\n".join(missing)
        )

    output = Path(out_dir)
    _prepare_output_directory(output, force)
    sprites_dir = output / "sprites"
    references_out = output / "references"
    references_out.mkdir(parents=True, exist_ok=True)

    processed_assets: list[ProcessedAIAsset] = []
    asset_records: list[dict[str, Any]] = []
    reference_records: list[dict[str, Any]] = []
    copied_artifacts: list[ReferenceArtifact] = []
    by_category: Counter[str] = Counter()

    for artifact in source_artifacts:
        reference = artifact.reference
        reference_dir = references_out / reference.category
        reference_dir.mkdir(parents=True, exist_ok=True)
        copied_image = reference_dir / artifact.image_path.name
        copied_metadata = reference_dir / artifact.metadata_path.name
        shutil.copy2(artifact.image_path, copied_image)
        shutil.copy2(artifact.metadata_path, copied_metadata)
        copied_artifacts.append(
            ReferenceArtifact(
                reference=reference,
                image_path=copied_image,
                metadata_path=copied_metadata,
                metadata=artifact.metadata,
                generated=artifact.generated,
            )
        )
        rel_reference = copied_image.relative_to(output).as_posix()
        rel_metadata = copied_metadata.relative_to(output).as_posix()
        metadata_image = artifact.metadata.get("image", {})
        reference_records.append(
            {
                "id": reference.id,
                "name": reference.name,
                "english_name": reference.english_name,
                "category": reference.category,
                "category_label": CATEGORY_LABELS[reference.category],
                "archetype": reference.archetype,
                "subject": reference.subject,
                "prompt": reference.prompt,
                "model": artifact.metadata.get("model", DEFAULT_ARK_MODEL),
                "file": rel_reference,
                "metadata_file": rel_metadata,
                "sha256": _sha256_file(copied_image),
                "width": metadata_image.get("width"),
                "height": metadata_image.get("height"),
                "elapsed_seconds": artifact.metadata.get("elapsed_seconds"),
            }
        )

        for variant in reference.variants():
            processed = process_variant(artifact.image_path, reference, variant)
            processed_assets.append(processed)
            category_dir = sprites_dir / reference.category
            category_dir.mkdir(parents=True, exist_ok=True)
            relative_path = Path("sprites") / reference.category / f"{variant.id}.png"
            target = output / relative_path
            processed.image.save(target, format="PNG", optimize=True)
            info = inspect_image(processed.image)
            by_category[reference.category] += 1
            asset_records.append(
                {
                    "id": variant.id,
                    "name": variant.name,
                    "english_name": variant.english_name,
                    "category": reference.category,
                    "category_label": CATEGORY_LABELS[reference.category],
                    "archetype": reference.archetype,
                    "theme": "seedream",
                    "theme_label": variant.suffix_label,
                    "variant": variant.suffix,
                    "scale": variant.pixel_scale,
                    "logical_width": processed.logical_width,
                    "logical_height": processed.logical_height,
                    "width": info["width"],
                    "height": info["height"],
                    "size": f"{info['width']}x{info['height']}",
                    "description": variant.description,
                    "tags": list(variant.tags),
                    "sparkles": variant.sparkles,
                    "file": relative_path.as_posix(),
                    "sha256": _sha256_file(target),
                    "transparent_background": True,
                    "alpha_values": info["alpha_values"],
                    "bbox": info["bbox"],
                    "palette_count": info["palette_count"],
                    "colors": info["colors"],
                    "source": {
                        "kind": "volcengine-seedream-reference",
                        "model": artifact.metadata.get("model", DEFAULT_ARK_MODEL),
                        "reference_id": reference.id,
                        "reference_file": rel_reference,
                        "reference_metadata": rel_metadata,
                        "reference_sha256": _sha256_file(copied_image),
                        "reference_size": [
                            processed.reference_width,
                            processed.reference_height,
                        ],
                        "prompt": reference.prompt,
                    },
                    "processing": {
                        "method": "alpha-clean+component-filter+median-cut+nearest",
                        "logical_size": variant.logical_size,
                        "pixel_scale": variant.pixel_scale,
                        "palette_colors_target": variant.palette_colors,
                        "add_outline": variant.add_outline,
                        "outline_hex": variant.outline_hex,
                        "sparkle_hex": variant.sparkle_hex,
                        "alpha_threshold": processed.alpha_threshold,
                        "logical_alpha_cutoff": processed.logical_alpha_cutoff,
                        "margin_ratio": processed.margin_ratio,
                        "removed_components": processed.removed_components,
                    },
                }
            )

    reference_contact = references_out / "contact-sheet.png"
    build_reference_contact_sheet(reference_contact, copied_artifacts)

    from . import __version__

    manifest: dict[str, Any] = {
        "schema_version": 2,
        "generator": {
            "name": "Pixel Forge",
            "version": __version__,
            "mode": "seedream-reference-to-pixel-pipeline",
            "dependency": "Pillow + NumPy + Requests",
        },
        "size_policy": {
            "min_width": MIN_SIZE,
            "max_width": MAX_SIZE,
            "min_height": MIN_SIZE,
            "max_height": MAX_SIZE,
            "note": "每个处理素材的宽高均在 16 到 64 像素之间",
        },
        "category_labels": resolve_category_labels(
            tuple(CATEGORY_LABELS),
            CATEGORY_LABELS,
        ),
        "category_colors": resolve_category_colors(tuple(CATEGORY_LABELS)),
        "source": {
            "provider": "volcengine-ark",
            "endpoint": DEFAULT_ARK_ENDPOINT,
            "model": DEFAULT_ARK_MODEL,
            "generation": {
                "size": "2K",
                "response_format": "url",
                "output_format": "png",
                "background": "transparent",
                "stream": False,
                "watermark": False,
            },
            "reference_count": len(reference_records),
            "references": reference_records,
            "contact_sheet": reference_contact.relative_to(output).as_posix(),
        },
        "totals": {
            "assets": len(asset_records),
            "references": len(reference_records),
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
    "ReferenceArtifact",
    "build_ai_pack",
    "build_reference_contact_sheet",
    "generate_references",
    "reference_path",
]

