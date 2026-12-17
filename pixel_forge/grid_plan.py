"""从项目级 JSON 清单加载自定义九宫格素材计划。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .catalog import CATEGORY_LABELS
from .grid_catalog import (
    GRID_CELL_COUNT,
    GridItemSpec,
    GridSheetSpec,
    validate_grid_sheets,
)

PLAN_SCHEMA_VERSION = 1


def _require_string(data: dict[str, Any], key: str, *, context: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{context} 缺少数值非空字符串字段：{key}")
    return value.strip()


def load_grid_plan(path: str | Path) -> tuple[GridSheetSpec, ...]:
    """读取并校验项目级九宫格 JSON 计划。"""

    plan_path = Path(path)
    try:
        raw = json.loads(plan_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"无法读取九宫格计划：{plan_path}：{exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValueError(f"九宫格计划不是合法 JSON：{plan_path}：{exc}") from exc
    if not isinstance(raw, dict):
        raise ValueError("九宫格计划顶层必须是 JSON 对象")
    if raw.get("schema_version") != PLAN_SCHEMA_VERSION:
        raise ValueError(
            f"九宫格计划 schema_version 必须为 {PLAN_SCHEMA_VERSION}"
        )
    raw_sheets = raw.get("sheets")
    if not isinstance(raw_sheets, list) or not raw_sheets:
        raise ValueError("九宫格计划必须包含非空 sheets 数组")

    sheets: list[GridSheetSpec] = []
    plan_default_size = raw.get("final_size", 16)
    if not isinstance(plan_default_size, int) or isinstance(plan_default_size, bool):
        raise ValueError("九宫格计划 final_size 必须是整数")
    for sheet_index, raw_sheet in enumerate(raw_sheets):
        context = f"sheets[{sheet_index}]"
        if not isinstance(raw_sheet, dict):
            raise ValueError(f"{context} 必须是对象")
        raw_items = raw_sheet.get("items")
        if not isinstance(raw_items, list) or len(raw_items) != GRID_CELL_COUNT:
            raise ValueError(f"{context}.items 必须包含 {GRID_CELL_COUNT} 个物品")
        items: list[GridItemSpec] = []
        for item_index, raw_item in enumerate(raw_items):
            item_context = f"{context}.items[{item_index}]"
            if not isinstance(raw_item, dict):
                raise ValueError(f"{item_context} 必须是对象")
            name = _require_string(raw_item, "name", context=item_context)
            category = _require_string(raw_item, "category", context=item_context)
            if category not in CATEGORY_LABELS:
                raise ValueError(
                    f"{item_context}.category 必须为：{', '.join(CATEGORY_LABELS)}"
                )
            tags = raw_item.get("tags", [])
            if not isinstance(tags, list) or not all(
                isinstance(tag, str) and tag.strip() for tag in tags
            ):
                raise ValueError(f"{item_context}.tags 必须是字符串数组")
            cell_index = raw_item.get("cell_index", item_index)
            if not isinstance(cell_index, int):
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
                    subject=raw_item.get("subject") or name,
                    tags=tuple(tag.strip() for tag in tags),
                    cell_index=cell_index,
                )
            )
        palette_colors = raw_sheet.get("palette_colors", 12)
        margin_ratio = raw_sheet.get("margin_ratio", 0.10)
        add_outline = raw_sheet.get("add_outline", True)
        final_size = raw_sheet.get("final_size", plan_default_size)
        if not isinstance(palette_colors, int) or isinstance(palette_colors, bool):
            raise ValueError(f"{context}.palette_colors 必须是整数")
        if not isinstance(margin_ratio, (int, float)) or isinstance(
            margin_ratio, bool
        ):
            raise ValueError(f"{context}.margin_ratio 必须是数字")
        if not isinstance(add_outline, bool):
            raise ValueError(f"{context}.add_outline 必须是布尔值")
        if not isinstance(final_size, int) or isinstance(final_size, bool):
            raise ValueError(f"{context}.final_size 必须是整数")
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
                outline_hex=_require_string(
                    raw_sheet,
                    "outline_hex",
                    context=context,
                ),
                palette_colors=palette_colors,
                margin_ratio=float(margin_ratio),
                add_outline=add_outline,
                final_size=final_size,
            )
        )
    result = tuple(sheets)
    validate_grid_sheets(result)
    return result


__all__ = ["PLAN_SCHEMA_VERSION", "load_grid_plan"]

