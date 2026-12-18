"""按可变宫格与内容模式处理像素素材。"""

from __future__ import annotations

import hashlib
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from .ai_processor import (
    _add_logical_outline,
    _hex_to_rgba,
    _keep_significant_components,
    _quantize_opaque_pixels,
)
from .catalog import AssetSpec
from .grid_catalog import (
    DEFAULT_COLUMNS,
    DEFAULT_ROWS,
    GridItemSpec,
    GridSheetSpec,
)
from .style_presets import style_label


@dataclass(frozen=True)
class ProcessedGridAsset:
    """由单个宫格处理完成的像素素材。"""

    spec: AssetSpec
    sheet: GridSheetSpec
    item: GridItemSpec
    image: Image.Image
    logical_width: int
    logical_height: int
    cell_index: int
    cell_row: int
    cell_column: int
    cell_box: tuple[int, int, int, int]
    subject_box: tuple[int, int, int, int]
    removed_components: int
    source_width: int
    source_height: int
    source_sha256: str
    background_mode: str
    content_mode: str
    alpha_threshold: int = 40
    logical_alpha_cutoff: int = 96


def grid_cell_box(
    width: int,
    height: int,
    cell_index: int,
    columns: int = DEFAULT_COLUMNS,
    rows: int = DEFAULT_ROWS,
) -> tuple[int, int, int, int]:
    """按等宽等分规则计算半开区间单元格边界。"""

    if columns < 1 or rows < 1:
        raise ValueError("宫格行列数必须为正整数")
    if not 0 <= cell_index < columns * rows:
        raise ValueError(f"宫格索引必须在 0..{columns * rows - 1}")
    column = cell_index % columns
    row = cell_index // columns
    left = int(round(column * width / columns))
    right = int(round((column + 1) * width / columns))
    top = int(round(row * height / rows))
    bottom = int(round((row + 1) * height / rows))
    return left, top, right, bottom


def _resize_logical_to_final(logical: np.ndarray, sheet: GridSheetSpec) -> np.ndarray:
    if sheet.pixel_scale == 1:
        return logical
    image = Image.fromarray(logical, mode="RGBA").resize(
        (sheet.final_size, sheet.final_size),
        Image.Resampling.NEAREST,
    )
    return np.asarray(image, dtype=np.uint8).copy()


def _sprite_cell_to_pixel(
    cell: np.ndarray,
    sheet: GridSheetSpec,
) -> tuple[np.ndarray, tuple[int, int, int, int], int, str]:
    height, width = cell.shape[:2]
    transparent_ratio = float(np.mean(cell[:, :, 3] < 40))
    if transparent_ratio >= 0.08:
        foreground = cell[:, :, 3] >= 40
        background_mode = "alpha"
    else:
        foreground = _border_connected_foreground(cell, color_threshold=34.0)
        background_mode = "border-key"
    cleaned = cell.copy()
    cleaned[~foreground] = (0, 0, 0, 0)
    cleaned[foreground, 3] = 255
    cell = cleaned

    height, width = cell.shape[:2]
    inset_x = max(2, int(round(width * 0.02)))
    inset_y = max(2, int(round(height * 0.02)))
    safe = cell[inset_y : height - inset_y, inset_x : width - inset_x]
    alpha = safe[:, :, 3]
    mask = alpha >= 40
    if float(mask.mean()) < 0.010:
        raise ValueError("sprite 宫格中没有足够的透明主体像素")
    ys, xs = np.where(mask)
    crop_left = int(xs.min())
    crop_top = int(ys.min())
    crop_right = int(xs.max()) + 1
    crop_bottom = int(ys.max()) + 1
    subject = safe[crop_top:crop_bottom, crop_left:crop_right].copy()
    subject_mask = subject[:, :, 3] >= 40
    subject[~subject_mask] = (0, 0, 0, 0)
    subject[subject_mask, 3] = 255

    crop_height, crop_width = subject.shape[:2]
    side = max(crop_height, crop_width)
    padding = int(round(side * sheet.margin_ratio))
    padded_side = side + padding * 2
    square = np.zeros((padded_side, padded_side, 4), dtype=np.uint8)
    offset_y = (padded_side - crop_height) // 2
    offset_x = (padded_side - crop_width) // 2
    square[
        offset_y : offset_y + crop_height,
        offset_x : offset_x + crop_width,
    ] = subject

    logical_size = sheet.logical_size_value
    resized = Image.fromarray(square, mode="RGBA").resize(
        (logical_size, logical_size),
        Image.Resampling.LANCZOS,
    )
    logical = np.asarray(resized, dtype=np.uint8).copy()
    logical_mask = logical[:, :, 3] >= 96
    logical_mask, removed = _keep_significant_components(
        logical_mask,
        min_ratio=0.03,
    )
    opaque_count = int(logical_mask.sum())
    minimum_pixels = max(8, logical_size * logical_size // 14)
    if opaque_count < minimum_pixels:
        raise ValueError(f"sprite 处理后的主体过小，仅有 {opaque_count} 个像素")
    opaque_pixels = logical[:, :, :3][logical_mask]
    quantized = _quantize_opaque_pixels(opaque_pixels, sheet.palette_colors)
    rgba = np.zeros((logical_size, logical_size, 4), dtype=np.uint8)
    rgba[logical_mask, :3] = quantized
    rgba[logical_mask, 3] = 255
    if sheet.add_outline:
        rgba = _add_logical_outline(rgba, _hex_to_rgba(sheet.outline_hex))

    subject_box = (
        inset_x + crop_left,
        inset_y + crop_top,
        inset_x + crop_right,
        inset_y + crop_bottom,
    )
    return _resize_logical_to_final(rgba, sheet), subject_box, removed, background_mode


def _opaque_cell_to_pixel(
    cell: np.ndarray,
    sheet: GridSheetSpec,
) -> tuple[np.ndarray, tuple[int, int, int, int], int, str]:
    """scene/tile 模式保留整格构图，只做像素化与调色板量化。"""

    height, width = cell.shape[:2]
    alpha = cell[:, :, 3].astype(np.float32)
    rgb = cell[:, :, :3].astype(np.float32)
    opaque = alpha >= 40
    if not opaque.any():
        raise ValueError(f"{sheet.content_mode} 宫格中没有可用内容")
    if not opaque.all():
        opaque_rgb = cell[:, :, :3][opaque]
        background = np.median(opaque_rgb, axis=0)
        factor = alpha[:, :, None] / 255.0
        rgb = rgb * factor + background[None, None, :] * (1.0 - factor)
    rgb_u8 = np.clip(np.round(rgb), 0, 255).astype(np.uint8)
    logical_size = sheet.logical_size_value
    resized = Image.fromarray(rgb_u8, mode="RGB").resize(
        (logical_size, logical_size),
        Image.Resampling.LANCZOS,
    )
    rgb_pixels = np.asarray(resized, dtype=np.uint8).reshape(-1, 3)
    quantized = _quantize_opaque_pixels(rgb_pixels, sheet.palette_colors).reshape(
        logical_size,
        logical_size,
        3,
    )
    rgba = np.empty((logical_size, logical_size, 4), dtype=np.uint8)
    rgba[:, :, :3] = quantized
    rgba[:, :, 3] = 255
    return _resize_logical_to_final(rgba, sheet), (0, 0, width, height), 0, "opaque-cell"


def _border_connected_foreground(
    cell: np.ndarray,
    *,
    color_threshold: float,
) -> np.ndarray:
    """从四边出发移除连通纯色背景，返回前景布尔掩码。"""

    height, width = cell.shape[:2]
    rgb = cell[:, :, :3].astype(np.int16)
    strip = max(2, min(8, min(height, width) // 50))
    border_pixels = np.concatenate(
        (
            rgb[:strip, :, :].reshape(-1, 3),
            rgb[-strip:, :, :].reshape(-1, 3),
            rgb[:, :strip, :].reshape(-1, 3),
            rgb[:, -strip:, :].reshape(-1, 3),
        ),
        axis=0,
    )
    background_color = np.median(border_pixels, axis=0)
    distance = np.sqrt(
        np.sum((rgb.astype(np.float32) - background_color) ** 2, axis=2)
    )
    candidate = (distance <= color_threshold) | (cell[:, :, 3] < 40)
    background = np.zeros((height, width), dtype=bool)
    queue: deque[tuple[int, int]] = deque()

    def enqueue(y: int, x: int) -> None:
        if candidate[y, x] and not background[y, x]:
            background[y, x] = True
            queue.append((y, x))

    for x in range(width):
        enqueue(0, x)
        enqueue(height - 1, x)
    for y in range(height):
        enqueue(y, 0)
        enqueue(y, width - 1)

    while queue:
        y, x = queue.popleft()
        if y > 0:
            enqueue(y - 1, x)
        if y + 1 < height:
            enqueue(y + 1, x)
        if x > 0:
            enqueue(y, x - 1)
        if x + 1 < width:
            enqueue(y, x + 1)
    return ~background


def process_grid_item(
    reference_path: str | Path,
    sheet: GridSheetSpec,
    item: GridItemSpec,
) -> ProcessedGridAsset:
    """裁切一个宫格并按 sprite/scene/tile 模式输出像素素材。"""

    source_path = Path(reference_path)
    image_bytes = source_path.read_bytes()
    source_sha256 = hashlib.sha256(image_bytes).hexdigest()
    with Image.open(source_path) as opened:
        if opened.mode != "RGBA":
            raise ValueError(f"宫格参考图不是 RGBA：{source_path}")
        grid = np.asarray(opened, dtype=np.uint8)
    source_height, source_width = grid.shape[:2]
    left, top, right, bottom = grid_cell_box(
        source_width,
        source_height,
        item.cell_index,
        sheet.columns,
        sheet.rows,
    )
    cell = grid[top:bottom, left:right]
    if sheet.content_mode == "sprite":
        rgba, local_subject_box, removed, background_mode = _sprite_cell_to_pixel(
            cell,
            sheet,
        )
    else:
        rgba, local_subject_box, removed, background_mode = _opaque_cell_to_pixel(
            cell,
            sheet,
        )
    subject_box = (
        left + local_subject_box[0],
        top + local_subject_box[1],
        left + local_subject_box[2],
        top + local_subject_box[3],
    )
    image = Image.fromarray(rgba, mode="RGBA")
    image.info.clear()
    row, column = sheet.position(item.cell_index)
    preset_label = style_label(sheet.style_preset)
    style_text = f"{preset_label}、" if preset_label else ""
    logical_size = sheet.logical_size_value
    scale_text = (
        f"{logical_size}×{logical_size} 逻辑像素并最近邻放大至 "
        if sheet.pixel_scale > 1
        else ""
    )
    asset_spec = AssetSpec(
        id=item.id,
        name=item.name,
        english_name=item.english_name,
        category=item.category,
        archetype=item.archetype,
        theme=sheet.style_preset or sheet.content_mode,
        scale=sheet.pixel_scale,
        description=(
            f"由「{sheet.name}」第 {row + 1} 行第 {column + 1} 列按"
            f"{sheet.mode_label}模式处理，采用{style_text}{sheet.palette_colors} 色"
            f"有限色板与 {scale_text}{sheet.final_size}×{sheet.final_size} 像素输出。"
        ),
        tags=(
            *item.tags,
            sheet.mode_label,
            *((preset_label,) if preset_label else ()),
            f"{sheet.final_size}px",
        ),
        sparkles=0,
    )
    return ProcessedGridAsset(
        spec=asset_spec,
        sheet=sheet,
        item=item,
        image=image,
        logical_width=sheet.logical_size_value,
        logical_height=sheet.logical_size_value,
        cell_index=item.cell_index,
        cell_row=row,
        cell_column=column,
        cell_box=(left, top, right, bottom),
        subject_box=subject_box,
        removed_components=removed,
        source_width=source_width,
        source_height=source_height,
        source_sha256=source_sha256,
        background_mode=background_mode,
        content_mode=sheet.content_mode,
    )


__all__ = [
    "ProcessedGridAsset",
    "_border_connected_foreground",
    "grid_cell_box",
    "process_grid_item",
]

