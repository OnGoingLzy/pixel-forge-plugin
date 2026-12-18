"""从项目级 JSON 计划加载可变宫格像素图配置。"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from .catalog import validate_category_slug
from .grid_catalog import (
    CONTENT_MODES,
    DEFAULT_COLUMNS,
    DEFAULT_FINAL_SIZE,
    DEFAULT_ROWS,
    REFERENCE_SIZES,
    GridItemSpec,
    GridSheetSpec,
    recommend_grid_for_count,
    validate_grid_sheets,
)

PLAN_SCHEMA_VERSION = 1


def _require_string(data: dict[str, Any], key: str, *, context: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context} 缺少数值非空字符串字段：{key}")
    return value.strip()


def _parse_category_labels(value: Any, *, context: str) -> dict[str, str]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise ValueError(f"{context} 必须是分类 ID 到显示名称的对象")
    labels: dict[str, str] = {}
    for raw_category, raw_label in value.items():
        try:
            category = validate_category_slug(raw_category)
        except ValueError as exc:
            raise ValueError(f"{context} 分类无效：{exc}") from exc
        if not isinstance(raw_label, str) or not raw_label.strip():
            raise ValueError(f"{context}.{category} 的显示名称不能为空")
        labels[category] = raw_label.strip()
    return labels


def _int_value(value: Any, *, context: str, allow_none: bool = False) -> int | None:
    if value is None and allow_none:
        return None
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{context} 必须是整数")
    return value


def _resolve_geometry(
    raw_sheet: dict[str, Any],
    raw_plan: dict[str, Any],
    item_count: int,
    *,
    context: str,
) -> tuple[int, int]:
    explicit_columns = raw_sheet.get("columns", raw_plan.get("columns"))
    explicit_rows = raw_sheet.get("rows", raw_plan.get("rows"))
    grid_size = raw_sheet.get("grid_size", raw_plan.get("grid_size"))
    auto_grid = raw_sheet.get("auto_grid", raw_plan.get("auto_grid", False))
    if not isinstance(auto_grid, bool):
        raise ValueError(f"{context}.auto_grid 必须是布尔值")

    if grid_size is not None:
        if grid_size == "auto":
            recommended = recommend_grid_for_count(item_count)
            cols = int(recommended["columns"])
            rows = int(recommended["rows"])
            if explicit_columns is not None or explicit_rows is not None:
                raise ValueError(
                    f"{context} 不能同时使用 grid_size='auto' 与 columns/rows"
                )
            return cols, rows
        size = _int_value(grid_size, context=f"{context}.grid_size")
        assert size is not None
        if explicit_columns is not None and explicit_columns != size:
            raise ValueError(f"{context}.columns 与 grid_size 冲突")
        if explicit_rows is not None and explicit_rows != size:
            raise ValueError(f"{context}.rows 与 grid_size 冲突")
        return size, size

    if explicit_columns is None and explicit_rows is None:
        if auto_grid:
            recommended = recommend_grid_for_count(item_count)
            return int(recommended["columns"]), int(recommended["rows"])
        return DEFAULT_COLUMNS, DEFAULT_ROWS

    if explicit_columns is not None:
        cols = _int_value(explicit_columns, context=f"{context}.columns")
        assert cols is not None
    if explicit_rows is not None:
        rows = _int_value(explicit_rows, context=f"{context}.rows")
        assert rows is not None
    if explicit_columns is None:
        cols = rows
    if explicit_rows is None:
        rows = cols
    return cols, rows


def load_grid_plan(path: str | Path) -> tuple[GridSheetSpec, ...]:
    """读取并校验项目级宫格计划，兼容 1.3 的 schema_version=1。"""

    plan_path = Path(path)
    try:
        raw = json.loads(plan_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"无法读取宫格计划：{plan_path}：{exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"宫格计划不是合法 JSON：{plan_path}：{exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("宫格计划顶层必须是 JSON 对象")
    if raw.get("schema_version") != PLAN_SCHEMA_VERSION:
        raise ValueError(
            f"宫格计划 schema_version 必须为 {PLAN_SCHEMA_VERSION}"
        )
    raw_sheets = raw.get("sheets")
    if not isinstance(raw_sheets, list) or not raw_sheets:
        raise ValueError("宫格计划必须包含非空 sheets 数组")

    plan_category_labels = _parse_category_labels(
        raw.get("category_labels"),
        context="category_labels",
    )
    plan_default_size = _int_value(
        raw.get("final_size", DEFAULT_FINAL_SIZE),
        context="final_size",
    )
    assert plan_default_size is not None
    plan_logical_size = _int_value(
        raw.get("logical_size"),
        context="logical_size",
        allow_none=True,
    )
    plan_content_mode = raw.get("content_mode", "sprite")
    if plan_content_mode not in CONTENT_MODES:
        raise ValueError(
            f"顶层 content_mode 必须为：{', '.join(CONTENT_MODES)}"
        )
    plan_style_preset = raw.get("style_preset", "")
    if not isinstance(plan_style_preset, str):
        raise ValueError("顶层 style_preset 必须是字符串")
    plan_reference_size = raw.get("reference_size", "1K")
    if plan_reference_size not in REFERENCE_SIZES:
        raise ValueError(
            f"顶层 reference_size 必须为：{', '.join(REFERENCE_SIZES)}"
        )

    sheets: list[GridSheetSpec] = []
    for sheet_index, raw_sheet in enumerate(raw_sheets):
        context = f"sheets[{sheet_index}]"
        if not isinstance(raw_sheet, dict):
            raise ValueError(f"{context} 必须是对象")
        raw_items = raw_sheet.get("items")
        if not isinstance(raw_items, list) or not raw_items:
            raise ValueError(f"{context}.items 必须包含至少 1 个条目")
        items: list[GridItemSpec] = []
        for item_index, raw_item in enumerate(raw_items):
            item_context = f"{context}.items[{item_index}]"
            if not isinstance(raw_item, dict):
                raise ValueError(f"{item_context} 必须是对象")
            name = _require_string(raw_item, "name", context=item_context)
            category = _require_string(raw_item, "category", context=item_context)
            try:
                category = validate_category_slug(category)
            except ValueError as exc:
                raise ValueError(f"{item_context}.category 无效：{exc}") from exc
            tags = raw_item.get("tags", [])
            if not isinstance(tags, list) or not all(
                isinstance(tag, str) and tag.strip() for tag in tags
            ):
                raise ValueError(f"{item_context}.tags 必须是字符串数组")
            cell_index = raw_item.get("cell_index", item_index)
            if not isinstance(cell_index, int) or isinstance(cell_index, bool):
                raise ValueError(f"{item_context}.cell_index 必须是整数")
            items.append(
                GridItemSpec(
                    id=_require_string(raw_item, "id", context=item_context),
                    name=name,
                    english_name=_require_string(
                        raw_item,
                        "english_name",
                        context=item_context,
                    ),
                    category=category,
                    archetype=_require_string(
                        raw_item,
                        "archetype",
                        context=item_context,
                    ),
                    subject=str(raw_item.get("subject") or name).strip(),
                    tags=tuple(tag.strip() for tag in tags),
                    cell_index=cell_index,
                )
            )

        columns, rows = _resolve_geometry(
            raw_sheet,
            raw,
            len(items),
            context=context,
        )
        if len(items) > columns * rows:
            raise ValueError(
                f"{context}.items 数量 {len(items)} 超过 {columns}×{rows} 容量"
            )

        palette_colors = raw_sheet.get(
            "palette_colors",
            raw.get("palette_colors", 12),
        )
        margin_ratio = raw_sheet.get(
            "margin_ratio",
            raw.get("margin_ratio", 0.10),
        )
        add_outline = raw_sheet.get(
            "add_outline",
            raw.get("add_outline", True),
        )
        final_size = raw_sheet.get("final_size", plan_default_size)
        logical_size = raw_sheet.get("logical_size", plan_logical_size)
        content_mode = raw_sheet.get("content_mode", plan_content_mode)
        style_preset = raw_sheet.get("style_preset", plan_style_preset)
        reference_size = raw_sheet.get("reference_size", plan_reference_size)
        outline_hex = raw_sheet.get(
            "outline_hex",
            raw.get("outline_hex", "#171622"),
        )
        append_prompt_suffix = raw_sheet.get(
            "append_prompt_suffix",
            raw.get("append_prompt_suffix", True),
        )
        sheet_category_labels = _parse_category_labels(
            raw_sheet.get("category_labels"),
            context=f"{context}.category_labels",
        )
        merged_category_labels = {
            **plan_category_labels,
            **sheet_category_labels,
        }
        if not isinstance(palette_colors, int) or isinstance(palette_colors, bool):
            raise ValueError(f"{context}.palette_colors 必须是整数")
        if not isinstance(margin_ratio, (int, float)) or isinstance(
            margin_ratio,
            bool,
        ):
            raise ValueError(f"{context}.margin_ratio 必须是数字")
        if not isinstance(add_outline, bool):
            raise ValueError(f"{context}.add_outline 必须是布尔值")
        final_size = _int_value(final_size, context=f"{context}.final_size")
        assert final_size is not None
        logical_size = _int_value(
            logical_size,
            context=f"{context}.logical_size",
            allow_none=True,
        )
        if not isinstance(append_prompt_suffix, bool):
            raise ValueError(f"{context}.append_prompt_suffix 必须是布尔值")
        if not isinstance(style_preset, str):
            raise ValueError(f"{context}.style_preset 必须是字符串")
        if not isinstance(reference_size, str):
            raise ValueError(f"{context}.reference_size 必须是字符串")
        if not isinstance(outline_hex, str) or not re.fullmatch(
            r"#[0-9a-fA-F]{6}",
            outline_hex.strip(),
        ):
            raise ValueError(f"{context}.outline_hex 必须是 #RRGGBB 颜色")
        sheets.append(
            GridSheetSpec(
                id=_require_string(raw_sheet, "id", context=context),
                name=_require_string(raw_sheet, "name", context=context),
                english_name=_require_string(
                    raw_sheet,
                    "english_name",
                    context=context,
                ),
                description=_require_string(
                    raw_sheet,
                    "description",
                    context=context,
                ),
                prompt=_require_string(raw_sheet, "prompt", context=context),
                items=tuple(items),
                columns=columns,
                rows=rows,
                content_mode=str(content_mode),
                outline_hex=outline_hex.strip(),
                palette_colors=palette_colors,
                margin_ratio=float(margin_ratio),
                add_outline=add_outline,
                final_size=final_size,
                logical_size=logical_size,
                reference_size=reference_size,
                style_preset=style_preset.strip(),
                category_labels=tuple(merged_category_labels.items()),
                append_prompt_suffix=append_prompt_suffix,
            )
        )
    result = tuple(sheets)
    validate_grid_sheets(result)
    return result


__all__ = ["PLAN_SCHEMA_VERSION", "load_grid_plan"]

