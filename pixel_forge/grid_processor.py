"""把 3×3 九宫格参考图按固定宫格裁切并处理为 16×16 透明素材。"""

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
    GRID_COLUMNS,
    GRID_ROWS,
    GridItemSpec,
    GridSheetSpec,
)


@dataclass(frozen=True)
class ProcessedGridAsset:
    """由九宫格单个单元格处理完成的 16×16 素材。"""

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
    alpha_threshold: int = 40
    logical_alpha_cutoff: int = 96


def grid_cell_box(
    width: int,
    height: int,
    cell_index: int,
) -> tuple[int, int, int, int]:
    """按等宽等高三行三列计算半开区间单元格边界。"""

    if not 0 <= cell_index < GRID_COLUMNS * GRID_ROWS:
        raise ValueError(f"宫格索引必须在 0..{GRID_COLUMNS * GRID_ROWS - 1}")
    column = cell_index % GRID_COLUMNS
    row = cell_index // GRID_COLUMNS
    left = int(round(column * width / GRID_COLUMNS))
    right = int(round((column + 1) * width / GRID_COLUMNS))
    top = int(round(row * height / GRID_ROWS))
    bottom = int(round((row + 1) * height / GRID_ROWS))
    return left, top, right, bottom


def _cell_to_pixel(
    cell: np.ndarray,
    sheet: GridSheetSpec,
) -> tuple[np.ndarray, tuple[int, int, int, int], int, str]:
    height, width = cell.shape[:2]
    transparent_ratio = float(np.mean(cell[:, :, 3] < 40))
    if transparent_ratio >= 0.08:
        foreground = cell[:, :, 3] >= 40
        background_mode = "alpha"
    else:
        # 对不透明纯色背景做“从单元格边界连通生长”的色键移除，
        # 只删除与边界相连的近白像素，保留物体内部白色高光。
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
    if float(mask.mean()) < 0.015:
        raise ValueError("九宫格单元格中没有足够的透明主体像素")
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

    resized = Image.fromarray(square, mode="RGBA").resize(
        (sheet.final_size, sheet.final_size),
        Image.Resampling.LANCZOS,
    )
    logical = np.asarray(resized, dtype=np.uint8).copy()
    logical_mask = logical[:, :, 3] >= 96
    logical_mask, removed = _keep_significant_components(
        logical_mask,
        min_ratio=0.03,
    )
    opaque_count = int(logical_mask.sum())
    minimum_pixels = max(10, sheet.final_size * sheet.final_size // 14)
    if opaque_count < minimum_pixels:
        raise ValueError(f"单元格处理后的主体过小，仅有 {opaque_count} 个像素")
    opaque_pixels = logical[:, :, :3][logical_mask]
    quantized = _quantize_opaque_pixels(opaque_pixels, sheet.palette_colors)
    rgba = np.zeros((sheet.final_size, sheet.final_size, 4), dtype=np.uint8)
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
    return rgba, subject_box, removed, background_mode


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
    """裁切一个宫格并输出 16×16 RGBA 像素素材。"""

    source_path = Path(reference_path)
    image_bytes = source_path.read_bytes()
    source_sha256 = hashlib.sha256(image_bytes).hexdigest()
    with Image.open(source_path) as opened:
        if opened.mode != "RGBA":
            raise ValueError(f"九宫格参考图不是 RGBA：{source_path}")
        grid = np.asarray(opened, dtype=np.uint8)
    source_height, source_width = grid.shape[:2]
    left, top, right, bottom = grid_cell_box(
        source_width,
        source_height,
        item.cell_index,
    )
    cell = grid[top:bottom, left:right]
    rgba, local_subject_box, removed, background_mode = _cell_to_pixel(cell, sheet)
    subject_box = (
        left + local_subject_box[0],
        top + local_subject_box[1],
        left + local_subject_box[2],
        top + local_subject_box[3],
    )
    image = Image.fromarray(rgba, mode="RGBA")
    image.info.clear()
    asset_spec = AssetSpec(
        id=item.id,
        name=item.name,
        english_name=item.english_name,
        category=item.category,
        archetype=item.archetype,
        theme=f"minecraft_magic_{sheet.final_size}",
        scale=1,
        description=(
            f"由「{sheet.name}」第 {item.row + 1} 行第 {item.column + 1} 列裁切处理，"
            f"采用 Minecraft 风格、{sheet.palette_colors} 色有限色板与 "
            f"{sheet.final_size}×{sheet.final_size} 像素输出。"
        ),
        tags=(*item.tags, "Minecraft", f"{sheet.final_size}px"),
        sparkles=0,
    )
    return ProcessedGridAsset(
        spec=asset_spec,
        sheet=sheet,
        item=item,
        image=image,
        logical_width=sheet.final_size,
        logical_height=sheet.final_size,
        cell_index=item.cell_index,
        cell_row=item.row,
        cell_column=item.column,
        cell_box=(left, top, right, bottom),
        subject_box=subject_box,
        removed_components=removed,
        source_width=source_width,
        source_height=source_height,
        source_sha256=source_sha256,
        background_mode=background_mode,
    )


__all__ = [
    "ProcessedGridAsset",
    "_border_connected_foreground",
    "grid_cell_box",
    "process_grid_item",
]

