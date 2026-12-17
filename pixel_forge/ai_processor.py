"""把 Seedream 参考图处理为严格像素网格的透明游戏素材。"""

from __future__ import annotations

import hashlib
import math
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from .ai_catalog import AIReferenceSpec, AIVariantSpec
from .catalog import AssetSpec

RGBA = tuple[int, int, int, int]


@dataclass(frozen=True)
class ProcessedAIAsset:
    """由参考图处理完成的单件素材。"""

    spec: AssetSpec
    variant: AIVariantSpec
    reference: AIReferenceSpec
    image: Image.Image
    logical_width: int
    logical_height: int
    reference_file: str
    reference_sha256: str
    reference_width: int
    reference_height: int
    alpha_threshold: int
    logical_alpha_cutoff: int
    margin_ratio: float
    removed_components: int


def _hex_to_rgba(value: str) -> RGBA:
    value = value.lstrip("#")
    return (
        int(value[0:2], 16),
        int(value[2:4], 16),
        int(value[4:6], 16),
        255,
    )


def _keep_significant_components(
    mask: np.ndarray,
    min_ratio: float = 0.01,
) -> tuple[np.ndarray, int]:
    """清除像素化后由边缘噪点产生的细小孤岛。"""

    height, width = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    components: list[list[tuple[int, int]]] = []
    for y in range(height):
        for x in range(width):
            if not mask[y, x] or seen[y, x]:
                continue
            queue: list[tuple[int, int]] = [(y, x)]
            seen[y, x] = True
            points: list[tuple[int, int]] = []
            for cy, cx in queue:
                points.append((cy, cx))
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = cy + dy, cx + dx
                    if (
                        0 <= ny < height
                        and 0 <= nx < width
                        and mask[ny, nx]
                        and not seen[ny, nx]
                    ):
                        seen[ny, nx] = True
                        queue.append((ny, nx))
            components.append(points)
    if not components:
        return mask, 0
    largest = max(len(points) for points in components)
    threshold = max(3, int(math.ceil(largest * min_ratio)))
    kept = np.zeros_like(mask, dtype=bool)
    removed = 0
    for points in components:
        if len(points) >= threshold:
            ys = [point[0] for point in points]
            xs = [point[1] for point in points]
            kept[ys, xs] = True
        else:
            removed += 1
    return kept, removed


def _quantize_opaque_pixels(pixels: np.ndarray, color_count: int) -> np.ndarray:
    """只对不透明像素做中位切分量化，避免透明区域浪费色板。"""

    count = len(pixels)
    if count == 0:
        return pixels.copy()
    colors = max(2, min(color_count, count))
    side = int(math.ceil(math.sqrt(count)))
    mosaic = np.empty((side * side, 3), dtype=np.uint8)
    mosaic[:count] = pixels
    mosaic[count:] = pixels[0]
    image = Image.fromarray(mosaic.reshape(side, side, 3), mode="RGB")
    quantized = image.quantize(
        colors=colors,
        method=Image.Quantize.MEDIANCUT,
        dither=Image.Dither.NONE,
    )
    palette = np.asarray(quantized.getpalette(), dtype=np.uint8).reshape(-1, 3)
    indices = np.asarray(quantized, dtype=np.uint8).reshape(-1)[:count]
    return palette[indices]


def _add_logical_outline(rgba: np.ndarray, outline: RGBA) -> np.ndarray:
    """在透明侧补一格轮廓，强化小尺寸图标的辨识度。"""

    opaque = rgba[:, :, 3] > 0
    dilated = np.zeros_like(opaque, dtype=bool)
    dilated[1:, :] |= opaque[:-1, :]
    dilated[:-1, :] |= opaque[1:, :]
    dilated[:, 1:] |= opaque[:, :-1]
    dilated[:, :-1] |= opaque[:, 1:]
    edge = dilated & ~opaque
    result = rgba.copy()
    result[edge] = outline
    return result


def _add_logical_sparkles(
    rgba: np.ndarray,
    *,
    count: int,
    seed_text: str,
    sparkle_color: RGBA,
    core_color: RGBA = (255, 248, 228, 255),
) -> np.ndarray:
    """在主体之外的安全透明区域添加确定性星屑。"""

    if count <= 0:
        return rgba
    height, width = rgba.shape[:2]
    opaque = rgba[:, :, 3] > 0
    candidates: list[tuple[int, int]] = []
    for y in range(2, height - 2):
        for x in range(2, width - 2):
            if not opaque[y - 1 : y + 2, x - 1 : x + 2].any():
                candidates.append((x, y))
    seed = int(hashlib.sha256(seed_text.encode("utf-8")).hexdigest()[:12], 16)
    random.Random(seed).shuffle(candidates)
    chosen: list[tuple[int, int]] = []
    for point in candidates:
        if all(
            abs(point[0] - other[0]) + abs(point[1] - other[1]) >= 5
            for other in chosen
        ):
            chosen.append(point)
            if len(chosen) >= count:
                break

    result = rgba.copy()
    for index, (x, y) in enumerate(chosen):
        result[y, x] = core_color
        if index == 0:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if result[ny, nx, 3] == 0:
                    result[ny, nx] = sparkle_color
        elif index % 2 == 0:
            nx, ny = x + 1, y
            if result[ny, nx, 3] == 0:
                result[ny, nx] = sparkle_color
    return result


def pixelate_reference(
    reference_path: str | Path,
    reference: AIReferenceSpec,
    variant: AIVariantSpec,
    *,
    alpha_threshold: int = 40,
    logical_alpha_cutoff: int = 96,
    margin_ratio: float = 0.12,
) -> tuple[Image.Image, int]:
    """将单张透明参考图处理为目标尺寸的硬边 RGBA 像素图标。"""

    source_path = Path(reference_path)
    with Image.open(source_path) as opened:
        source = opened.convert("RGBA")
    source_array = np.asarray(source, dtype=np.uint8)
    alpha = source_array[:, :, 3]
    transparent_ratio = float(np.mean(alpha < alpha_threshold))
    if transparent_ratio < 0.03:
        raise ValueError(
            f"参考图 {source_path.name} 未提供有效透明背景，"
            f"透明像素占比仅 {transparent_ratio:.2%}"
        )

    strict_mask = alpha >= alpha_threshold
    ys, xs = np.where(strict_mask)
    if not len(xs):
        raise ValueError(f"参考图 {source_path.name} 不存在有效主体")
    cropped = source_array[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1].copy()
    cropped_mask = cropped[:, :, 3] >= alpha_threshold
    cropped[~cropped_mask] = (0, 0, 0, 0)
    cropped[cropped_mask, 3] = 255

    crop_height, crop_width = cropped.shape[:2]
    side = max(crop_height, crop_width)
    padding = int(round(side * margin_ratio))
    padded_side = side + padding * 2
    square = np.zeros((padded_side, padded_side, 4), dtype=np.uint8)
    offset_y = (padded_side - crop_height) // 2
    offset_x = (padded_side - crop_width) // 2
    square[
        offset_y : offset_y + crop_height,
        offset_x : offset_x + crop_width,
    ] = cropped

    logical_size = variant.logical_size
    resized = Image.fromarray(square, mode="RGBA").resize(
        (logical_size, logical_size),
        Image.Resampling.LANCZOS,
    )
    logical_array = np.asarray(resized, dtype=np.uint8).copy()
    mask = logical_array[:, :, 3] >= logical_alpha_cutoff
    mask, removed_components = _keep_significant_components(mask)
    opaque_count = int(mask.sum())
    if opaque_count < max(10, logical_size * logical_size // 30):
        raise ValueError(
            f"{variant.id} 处理后主体过小，仅有 {opaque_count} 个逻辑像素"
        )

    opaque_pixels = logical_array[:, :, :3][mask]
    quantized_pixels = _quantize_opaque_pixels(opaque_pixels, variant.palette_colors)
    logical = np.zeros((logical_size, logical_size, 4), dtype=np.uint8)
    logical[mask, :3] = quantized_pixels
    logical[mask, 3] = 255
    if variant.add_outline:
        logical = _add_logical_outline(logical, _hex_to_rgba(variant.outline_hex))
    if variant.sparkles:
        logical = _add_logical_sparkles(
            logical,
            count=variant.sparkles,
            seed_text=f"{reference.id}:{variant.suffix}",
            sparkle_color=_hex_to_rgba(variant.sparkle_hex),
        )

    final = Image.fromarray(logical, mode="RGBA").resize(
        (variant.final_size, variant.final_size),
        Image.Resampling.NEAREST,
    )
    final.info.clear()
    return final, removed_components


def process_variant(
    reference_path: str | Path,
    reference: AIReferenceSpec,
    variant: AIVariantSpec,
) -> ProcessedAIAsset:
    """处理单个版本并附带完整来源信息。"""

    source_path = Path(reference_path)
    image_bytes = source_path.read_bytes()
    reference_sha256 = hashlib.sha256(image_bytes).hexdigest()
    with Image.open(source_path) as opened:
        reference_width, reference_height = opened.size
    image, removed_components = pixelate_reference(source_path, reference, variant)
    asset_spec = AssetSpec(
        id=variant.id,
        name=variant.name,
        english_name=variant.english_name,
        category=reference.category,
        archetype=reference.archetype,
        theme="seedream",
        scale=variant.pixel_scale,
        description=variant.description,
        tags=variant.tags,
        sparkles=variant.sparkles,
    )
    return ProcessedAIAsset(
        spec=asset_spec,
        variant=variant,
        reference=reference,
        image=image,
        logical_width=variant.logical_size,
        logical_height=variant.logical_size,
        reference_file=source_path.as_posix(),
        reference_sha256=reference_sha256,
        reference_width=reference_width,
        reference_height=reference_height,
        alpha_threshold=40,
        logical_alpha_cutoff=96,
        margin_ratio=0.12,
        removed_components=removed_components,
    )


__all__ = [
    "ProcessedAIAsset",
    "pixelate_reference",
    "process_variant",
]

