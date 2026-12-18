"""宫格参考图的离线布局诊断，用于 4×4 至 6×6 密集计划复核。"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from .grid_catalog import GridSheetSpec, grid_quality_warnings
from .grid_pipeline import grid_reference_path
from .grid_processor import _border_connected_foreground, grid_cell_box


@dataclass(frozen=True)
class LayoutCellReport:
    cell_index: int
    row: int
    column: int
    expected: bool
    occupied: bool
    coverage: float
    components: int
    touches_edge: bool


@dataclass(frozen=True)
class LayoutSheetReport:
    sheet_id: str
    name: str
    reference_file: str
    columns: int
    rows: int
    content_mode: str
    status: str
    expected_cells: tuple[int, ...]
    detected_cells: tuple[int, ...]
    missing_cells: tuple[int, ...]
    extra_cells: tuple[int, ...]
    cells: tuple[LayoutCellReport, ...]
    warnings: tuple[str, ...]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _component_count(mask: np.ndarray) -> int:
    height, width = mask.shape
    if not mask.any():
        return 0
    image = Image.fromarray((mask.astype(np.uint8) * 255), mode="L").resize(
        (64, 64),
        Image.Resampling.NEAREST,
    )
    small = np.asarray(image) >= 128
    seen = np.zeros_like(small, dtype=bool)
    count = 0
    for y in range(64):
        for x in range(64):
            if not small[y, x] or seen[y, x]:
                continue
            queue = [(y, x)]
            seen[y, x] = True
            area = 0
            for cy, cx in queue:
                area += 1
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = cy + dy, cx + dx
                    if (
                        0 <= ny < 64
                        and 0 <= nx < 64
                        and small[ny, nx]
                        and not seen[ny, nx]
                    ):
                        seen[ny, nx] = True
                        queue.append((ny, nx))
            if area >= 4:
                count += 1
    return count


def _cell_mask(cell: np.ndarray) -> np.ndarray:
    if float(np.mean(cell[:, :, 3] < 40)) >= 0.08:
        return cell[:, :, 3] >= 40
    return _border_connected_foreground(cell, color_threshold=34.0)


def _analyze_sheet(sheet: GridSheetSpec, refs_dir: Path) -> LayoutSheetReport:
    reference_file = grid_reference_path(refs_dir, sheet)
    expected_cells = tuple(sorted(item.cell_index for item in sheet.items))
    base_warnings = list(grid_quality_warnings(sheet))
    if not reference_file.is_file():
        return LayoutSheetReport(
            sheet_id=sheet.id,
            name=sheet.name,
            reference_file=reference_file.as_posix(),
            columns=sheet.columns,
            rows=sheet.rows,
            content_mode=sheet.content_mode,
            status="error",
            expected_cells=expected_cells,
            detected_cells=(),
            missing_cells=expected_cells,
            extra_cells=(),
            cells=(),
            warnings=tuple([f"参考图不存在：{reference_file}", *base_warnings]),
        )
    with Image.open(reference_file) as opened:
        if opened.mode != "RGBA":
            raise ValueError(f"参考图不是 RGBA：{reference_file}")
        image = np.asarray(opened, dtype=np.uint8)
    source_height, source_width = image.shape[:2]
    expected_set = set(expected_cells)
    cell_reports: list[LayoutCellReport] = []
    detected_cells: list[int] = []
    for cell_index in range(sheet.cell_count):
        left, top, right, bottom = grid_cell_box(
            source_width,
            source_height,
            cell_index,
            sheet.columns,
            sheet.rows,
        )
        cell = image[top:bottom, left:right]
        height, width = cell.shape[:2]
        inset_x = max(1, int(round(width * 0.01)))
        inset_y = max(1, int(round(height * 0.01)))
        safe = cell[inset_y : height - inset_y, inset_x : width - inset_x]
        mask = _cell_mask(safe)
        coverage = float(mask.mean()) if mask.size else 0.0
        occupied = coverage >= 0.005 and bool(mask.any())
        if occupied:
            detected_cells.append(cell_index)
        row, column = sheet.position(cell_index)
        touches_edge = bool(
            sheet.content_mode == "sprite"
            and occupied
            and (mask[0, :].any() or mask[-1, :].any() or mask[:, 0].any() or mask[:, -1].any())
        )
        cell_reports.append(
            LayoutCellReport(
                cell_index=cell_index,
                row=row,
                column=column,
                expected=cell_index in expected_set,
                occupied=occupied,
                coverage=round(coverage, 6),
                components=_component_count(mask)
                if sheet.content_mode == "sprite" and occupied
                else 0,
                touches_edge=touches_edge,
            )
        )
    detected_set = set(detected_cells)
    missing = sorted(expected_set - detected_set)
    extra = sorted(detected_set - expected_set)
    warnings = list(base_warnings)
    if missing:
        warnings.append(f"计划有内容但未检测到主体的格子：{missing}")
    if extra:
        warnings.append(f"未映射但检测到内容的格子：{extra}")
    for cell in cell_reports:
        if cell.expected and cell.occupied and cell.touches_edge:
            warnings.append(
                f"格子 {cell.cell_index}（第 {cell.row + 1} 行第 {cell.column + 1} 列）"
                "主体疑似贴近或跨越宫格边界"
            )
    status = "ok" if not missing and not extra else "warning"
    return LayoutSheetReport(
        sheet_id=sheet.id,
        name=sheet.name,
        reference_file=reference_file.as_posix(),
        columns=sheet.columns,
        rows=sheet.rows,
        content_mode=sheet.content_mode,
        status=status,
        expected_cells=expected_cells,
        detected_cells=tuple(detected_cells),
        missing_cells=tuple(missing),
        extra_cells=tuple(extra),
        cells=tuple(cell_reports),
        warnings=tuple(warnings),
    )


def analyze_layout(
    sheets: tuple[GridSheetSpec, ...],
    refs_dir: str | Path,
) -> list[LayoutSheetReport]:
    root = Path(refs_dir)
    return [_analyze_sheet(sheet, root) for sheet in sheets]


def render_layout_report(report: LayoutSheetReport) -> str:
    lines = [
        f"[{report.status.upper()}] {report.sheet_id}「{report.name}」"
        f" {report.columns}×{report.rows} / {report.content_mode}",
        f"参考图：{report.reference_file}",
    ]
    if report.cells:
        by_index = {cell.cell_index: cell for cell in report.cells}
        lines.append("布局矩阵（O=已映射且有内容，!=预期但空，?=未映射但有内容，.=空）")
        for row in range(report.rows):
            symbols = []
            for column in range(report.columns):
                cell = by_index[row * report.columns + column]
                if cell.expected and cell.occupied:
                    symbols.append("O")
                elif cell.expected:
                    symbols.append("!")
                elif cell.occupied:
                    symbols.append("?")
                else:
                    symbols.append(".")
            lines.append("  " + " ".join(symbols))
    lines.append(
        f"预期 {len(report.expected_cells)} 格，检测到 {len(report.detected_cells)} 格；"
        f"缺失 {list(report.missing_cells)}，额外 {list(report.extra_cells)}"
    )
    for warning in report.warnings:
        lines.append(f"提示：{warning}")
    return "\n".join(lines)


__all__ = [
    "LayoutCellReport",
    "LayoutSheetReport",
    "analyze_layout",
    "render_layout_report",
]

