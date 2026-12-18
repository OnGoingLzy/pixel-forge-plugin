"""可变宫格像素图的数据模型、提示词补全与内置示例。"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .catalog import validate_category_slug
from .style_presets import STYLE_PRESETS, get_style_preset, style_label

DEFAULT_COLUMNS = 3
DEFAULT_ROWS = 3
GRID_COLUMNS = DEFAULT_COLUMNS
GRID_ROWS = DEFAULT_ROWS
GRID_CELL_COUNT = GRID_COLUMNS * GRID_ROWS
MIN_GRID_AXIS = 1
MAX_GRID_AXIS = 6
MIN_FINAL_SIZE = 16
MAX_FINAL_SIZE = 64
DEFAULT_FINAL_SIZE = 16
MIN_LOGICAL_SIZE = 4
CONTENT_MODES = ("sprite", "scene", "tile")
REFERENCE_SIZES = ("1K", "1.5K", "2K")

MODE_LABELS = {
    "sprite": "独立主体",
    "scene": "完整场景",
    "tile": "无缝纹理",
}


@dataclass(frozen=True)
class GridItemSpec:
    """宫格中的一个素材条目。"""

    id: str
    name: str
    english_name: str
    category: str
    archetype: str
    subject: str
    tags: tuple[str, ...]
    cell_index: int


@dataclass(frozen=True)
class GridSheetSpec:
    """一次模型调用生成的宫格参考图及其处理配置。"""

    id: str
    name: str
    english_name: str
    description: str
    prompt: str
    items: tuple[GridItemSpec, ...]
    columns: int = DEFAULT_COLUMNS
    rows: int = DEFAULT_ROWS
    content_mode: str = "sprite"
    outline_hex: str = "#171622"
    palette_colors: int = 12
    margin_ratio: float = 0.10
    add_outline: bool = True
    final_size: int = DEFAULT_FINAL_SIZE
    logical_size: int | None = None
    reference_size: str = "1K"
    style_preset: str = ""
    category_labels: tuple[tuple[str, str], ...] = ()
    append_prompt_suffix: bool = True

    @property
    def cell_count(self) -> int:
        return self.columns * self.rows

    @property
    def logical_size_value(self) -> int:
        return self.logical_size or self.final_size

    @property
    def pixel_scale(self) -> int:
        return self.final_size // self.logical_size_value

    @property
    def layout_label(self) -> str:
        return f"{self.columns}×{self.rows}"

    @property
    def mode_label(self) -> str:
        return MODE_LABELS[self.content_mode]

    @property
    def style_label(self) -> str:
        return style_label(self.style_preset) or "用户自定义风格"

    def category_label_map(self) -> dict[str, str]:
        return dict(self.category_labels)

    def position(self, cell_index: int) -> tuple[int, int]:
        if not 0 <= cell_index < self.cell_count:
            raise ValueError(f"宫格索引必须在 0..{self.cell_count - 1}")
        return divmod(cell_index, self.columns)


def grid_geometry_label(columns: int, rows: int) -> str:
    if columns == 1 and rows == 1:
        return "单幅正方形画面"
    return f"{columns}列×{rows}行宫格"


def _chinese_number(value: int) -> str:
    return {1: "一", 2: "二", 3: "三", 4: "四", 5: "五", 6: "六"}.get(
        value,
        str(value),
    )


def _has_grid_geometry(prompt: str, columns: int, rows: int) -> bool:
    normalized = re.sub(r"\s+", "", prompt).lower()
    if columns == 1 and rows == 1:
        if any(marker in normalized for marker in ("单幅", "单格", "单图", "1×1", "1x1")):
            return True
    else:
        if columns == 3 and rows == 3 and "九宫格" in normalized:
            return True
        col_cn = _chinese_number(columns)
        row_cn = _chinese_number(rows)
        if f"{columns}列" in normalized and f"{rows}行" in normalized:
            return True
        if f"{col_cn}列" in normalized and f"{row_cn}行" in normalized:
            return True
    return any(
        marker in normalized
        for marker in (
            f"{columns}×{rows}",
            f"{columns}x{rows}",
            f"{columns}*{rows}",
        )
    )


def effective_grid_prompt(sheet: GridSheetSpec) -> str:
    """只补中性技术约束；风格与内容由用户提示词或可选预设决定。"""

    prompt = sheet.prompt.strip()
    if not sheet.append_prompt_suffix:
        return prompt
    normalized = re.sub(r"\s+", "", prompt).lower()
    clauses: list[str] = []

    if not _has_grid_geometry(prompt, sheet.columns, sheet.rows):
        if sheet.columns == 1 and sheet.rows == 1:
            clauses.append("单幅完整正方形画面，不额外分割")
        else:
            clauses.append(
                f"画面等分为{sheet.columns}列×{sheet.rows}行宫格，格子等大，"
                "不画可见网格线，每格内容不跨格"
            )

    if sheet.content_mode == "sprite":
        if not any(
            marker in normalized
            for marker in ("透明背景", "透明底", "transparentbackground")
        ):
            clauses.append("纯透明背景")
        if not any(
            marker in normalized
            for marker in ("每格只放一个", "每格仅放一个", "独立物品", "独立主体")
        ):
            clauses.append("每格只放一个独立主体并居中，主体不跨格")
    elif sheet.content_mode == "scene":
        if not any(
            marker in normalized
            for marker in ("完整场景", "完整画面", "铺满格内", "保留完整背景")
        ):
            clauses.append(
                "每格是一幅完整正方形像素场景，构图铺满格内内容区并保留完整背景，不跨格"
            )
    else:
        if not any(
            marker in normalized
            for marker in ("无缝平铺", "无缝纹理", "seamless")
        ):
            clauses.append(
                "每格是一块可无缝平铺的正方形像素纹理，纹理铺满整格，"
                "不画边框、格线或透明留白"
            )

    occupied = sorted(item.cell_index for item in sheet.items)
    if len(occupied) < sheet.cell_count:
        positions = "、".join(
            f"第{index // sheet.columns + 1}行第{index % sheet.columns + 1}列"
            for index in occupied
        )
        clauses.append(f"仅绘制{positions}，其余格保持空白")

    preset = get_style_preset(sheet.style_preset)
    if preset and not any(marker in normalized for marker in preset.markers):
        clauses.append(preset.prompt_fragment)

    logical = sheet.logical_size_value
    final = sheet.final_size
    if logical != final:
        logical_markers = (
            f"{logical}×{logical}",
            f"{logical}x{logical}",
            f"{logical}*{logical}",
        )
        final_markers = (
            f"{final}×{final}",
            f"{final}x{final}",
            f"{final}*{final}",
        )
        if not any(marker in normalized for marker in logical_markers) or not any(
            marker in normalized for marker in final_markers
        ):
            clauses.append(
                f"逻辑像素网格{logical}×{logical}，最近邻放大至{final}×{final}像素"
            )
    else:
        size_markers = (
            f"{final}×{final}",
            f"{final}x{final}",
            f"{final}*{final}",
        )
        if not any(marker in normalized for marker in size_markers):
            clauses.append(f"目标{final}×{final}像素点阵")

    if "无文字" not in normalized and "notext" not in normalized:
        clauses.append("无文字")
    if "无水印" not in normalized and "nowatermark" not in normalized:
        clauses.append("无水印")
    if not clauses:
        return prompt
    return prompt.rstrip() + " 技术约束：" + "；".join(clauses) + "。"


def recommend_grid_for_count(item_count: int) -> dict[str, object]:
    """按数量推荐尽量紧凑的 1×1 至 6×6 宫格。"""

    if not isinstance(item_count, int) or isinstance(item_count, bool) or item_count < 1:
        raise ValueError("素材数量必须是正整数")
    remaining = item_count
    sheets: list[dict[str, object]] = []
    while remaining > 0:
        if remaining <= 1:
            columns = rows = 1
        elif remaining <= 4:
            columns = rows = 2
        elif remaining <= 9:
            columns = rows = 3
        elif remaining <= 16:
            columns = rows = 4
        elif remaining <= 25:
            columns = rows = 5
        else:
            columns = rows = 6
        take = min(remaining, columns * rows)
        sheets.append(
            {
                "columns": columns,
                "rows": rows,
                "capacity": columns * rows,
                "item_count": take,
                "recommended_reference_size": suggest_reference_size(
                    columns,
                    rows,
                ),
            }
        )
        remaining -= take
    return {
        "item_count": item_count,
        "sheet_count": len(sheets),
        "grid_size": sheets[0]["columns"],
        "columns": sheets[0]["columns"],
        "rows": sheets[0]["rows"],
        "capacity": sheets[0]["capacity"],
        "recommended_reference_size": sheets[0]["recommended_reference_size"],
        "sheets": sheets,
        "warnings": _layout_density_warnings(
            int(sheets[0]["columns"]),
            int(sheets[0]["rows"]),
        ),
    }


def suggest_reference_size(columns: int, rows: int) -> str:
    density = max(columns, rows)
    if density >= 6:
        return "2K"
    if density >= 5:
        return "1.5K"
    return "1K"


def _layout_density_warnings(columns: int, rows: int) -> list[str]:
    cells = columns * rows
    if cells >= 36:
        return [
            "6×6 单图包含 36 个区域，模型漏画、错序和跨格风险最高；"
            "建议使用 2K 参考图、逐行明确列出内容，并先运行 layout-check。"
        ]
    if cells >= 25:
        return [
            "5×5 单图包含 25 个区域，建议逐行列出内容、使用 1.5K/2K 参考图，"
            "并在处理前运行 layout-check。"
        ]
    return []


def grid_quality_warnings(sheet: GridSheetSpec) -> list[str]:
    warnings = _layout_density_warnings(sheet.columns, sheet.rows)
    if sheet.content_mode == "sprite" and sheet.cell_count >= 25 and sheet.items:
        sparse_count = sheet.cell_count - len(sheet.items)
        if sparse_count:
            warnings.append(
                f"高密度宫格仍有 {sparse_count} 个空格；稀疏映射比满格更依赖模型遵守空格位置。"
            )
    if sheet.content_mode == "tile" and sheet.add_outline:
        warnings.append("tile 模式不会补外轮廓，add_outline 对该模式不生效。")
    return warnings


def _item(
    cell_index: int,
    item_id: str,
    name: str,
    english_name: str,
    category: str,
    archetype: str,
    tags: tuple[str, ...],
) -> GridItemSpec:
    return GridItemSpec(
        id=item_id,
        name=name,
        english_name=english_name,
        category=category,
        archetype=archetype,
        subject=name,
        tags=tags,
        cell_index=cell_index,
    )


GRID_SHEETS: tuple[GridSheetSpec, ...] = (
    GridSheetSpec(
        id="arcane_workshop",
        name="奥术工坊九宫格",
        english_name="Arcane Workshop Grid",
        description="以施法武器、法师防具和奥术消耗品为主题的 Minecraft 风格九宫格。",
        prompt=(
            "生成一张正方形3列×3行九宫格游戏素材表，纯透明背景，"
            "九个格子完全等大，格与格之间留宽透明间隔，每格只放一个独立物品并居中，"
            "物品不跨格。全部是Minecraft风格奇幻魔法物品，16×16像素点阵放大，"
            "清晰方块像素，粗深色轮廓，有限色板，无文字无数字无水印无投影。"
            "第一行：紫水晶长剑、火焰法杖、霜晶长弓；"
            "第二行：蓝紫法师帽、附魔长袍、符文圆盾；"
            "第三行：蓝色法力药水、紫色魔法书、青色魂火提灯。"
        ),
        items=(
            _item(0, "arcane_crystal_sword", "奥术水晶剑", "Arcane Crystal Sword", "weapons", "sword", ("魔法", "剑")),
            _item(1, "ember_mage_staff", "余烬法杖", "Ember Mage Staff", "weapons", "staff", ("魔法", "法杖")),
            _item(2, "frost_crystal_bow", "霜晶长弓", "Frost Crystal Bow", "weapons", "bow", ("魔法", "弓")),
            _item(3, "mage_hat", "星纹法师帽", "Starlit Mage Hat", "equipment", "helmet", ("魔法", "头部")),
            _item(4, "enchanted_robe", "附魔长袍", "Enchanted Robe", "equipment", "armor", ("魔法", "身体")),
            _item(5, "rune_shield", "符文圆盾", "Runed Round Shield", "equipment", "shield", ("魔法", "副手")),
            _item(6, "mana_potion", "蓝色法力药水", "Azure Mana Potion", "items", "potion", ("魔法", "药水")),
            _item(7, "arcane_tome", "紫色魔法书", "Arcane Spell Tome", "items", "book", ("魔法", "书籍")),
            _item(8, "soul_lantern", "魂火提灯", "Soulfire Lantern", "items", "lantern", ("魔法", "照明")),
        ),
        style_preset="minecraft",
    ),
    GridSheetSpec(
        id="mystic_vault",
        name="秘法宝库九宫格",
        english_name="Mystic Vault Grid",
        description="以暗影武器、附魔饰品和任务道具为主题的 Minecraft 风格九宫格。",
        prompt=(
            "生成一张正方形3列×3行九宫格游戏素材表，纯透明背景，"
            "九个格子完全等大，格与格之间留宽透明间隔，每格只放一个独立物品并居中，"
            "物品不跨格。全部是Minecraft风格奇幻魔法物品，16×16像素点阵放大，"
            "清晰方块像素，粗深色轮廓，有限色板，无文字无数字无水印无投影。"
            "第一行：虚空匕首、雷霆战锤、翡翠权杖；"
            "第二行：星辉护符、附魔戒指、水晶战靴；"
            "第三行：远古金钥匙、紫水晶簇、传送卷轴。"
        ),
        items=(
            _item(0, "void_dagger", "虚空匕首", "Void Dagger", "weapons", "dagger", ("魔法", "匕首")),
            _item(1, "storm_warhammer", "雷霆战锤", "Storm Warhammer", "weapons", "hammer", ("魔法", "战锤")),
            _item(2, "emerald_scepter", "翡翠权杖", "Emerald Scepter", "weapons", "staff", ("魔法", "权杖")),
            _item(3, "starlight_amulet", "星辉护符", "Starlight Amulet", "equipment", "amulet", ("魔法", "饰品")),
            _item(4, "enchanter_ring", "附魔戒指", "Enchanter Ring", "equipment", "ring", ("魔法", "戒指")),
            _item(5, "crystal_boots", "水晶战靴", "Crystal Greaves", "equipment", "boots", ("魔法", "脚部")),
            _item(6, "ancient_golden_key", "远古金钥匙", "Ancient Golden Key", "items", "key", ("魔法", "钥匙")),
            _item(7, "amethyst_cluster", "紫水晶簇", "Amethyst Cluster", "items", "crystal", ("魔法", "水晶")),
            _item(8, "teleport_scroll", "传送卷轴", "Teleport Scroll", "items", "scroll", ("魔法", "卷轴")),
        ),
        style_preset="minecraft",
    ),
)


def validate_grid_sheets(sheets: tuple[GridSheetSpec, ...]) -> None:
    """校验宫格、模式、尺寸与映射；不限制用户内容或分类。"""

    errors: list[str] = []
    if not sheets:
        raise ValueError("宫格目录不能为空")
    sheet_ids: set[str] = set()
    item_ids: set[str] = set()
    for sheet in sheets:
        if sheet.id in sheet_ids:
            errors.append(f"宫格 ID 重复：{sheet.id}")
        sheet_ids.add(sheet.id)
        if not sheet.prompt.strip():
            errors.append(f"{sheet.id} 提示词不能为空")
        for field_name, value in (("columns", sheet.columns), ("rows", sheet.rows)):
            if not isinstance(value, int) or isinstance(value, bool):
                errors.append(f"{sheet.id} {field_name} 必须是整数")
            elif not MIN_GRID_AXIS <= value <= MAX_GRID_AXIS:
                errors.append(
                    f"{sheet.id} {field_name}={value} 超出 "
                    f"{MIN_GRID_AXIS}..{MAX_GRID_AXIS}"
                )
        capacity = (
            sheet.columns * sheet.rows
            if isinstance(sheet.columns, int) and isinstance(sheet.rows, int)
            else 0
        )
        if not 1 <= len(sheet.items) <= max(1, capacity):
            errors.append(
                f"{sheet.id} 必须包含 1..{max(1, capacity)} 个条目，实际为 {len(sheet.items)}"
            )
        indices = [item.cell_index for item in sheet.items]
        if any(not isinstance(index, int) or isinstance(index, bool) for index in indices):
            errors.append(f"{sheet.id} 的 cell_index 必须是整数")
        elif capacity:
            if any(index < 0 or index >= capacity for index in indices):
                errors.append(f"{sheet.id} 的 cell_index 必须位于 0..{capacity - 1}")
            if len(set(indices)) != len(indices):
                errors.append(f"{sheet.id} 的 cell_index 不能重复")
        if sheet.content_mode not in CONTENT_MODES:
            errors.append(
                f"{sheet.id} content_mode={sheet.content_mode!r} 无效；"
                f"可选值：{', '.join(CONTENT_MODES)}"
            )
        if sheet.style_preset and sheet.style_preset not in STYLE_PRESETS:
            errors.append(
                f"{sheet.id} style_preset={sheet.style_preset!r} 无效；"
                f"可选值：{', '.join(sorted(STYLE_PRESETS))}"
            )
        if sheet.reference_size not in REFERENCE_SIZES:
            errors.append(
                f"{sheet.id} reference_size 必须为 {', '.join(REFERENCE_SIZES)}"
            )
        for category, label in sheet.category_labels:
            try:
                validate_category_slug(category)
            except ValueError as exc:
                errors.append(f"{sheet.id} 分类标签无效：{exc}")
            if not isinstance(label, str) or not label.strip():
                errors.append(f"{sheet.id} 分类 {category!r} 的显示名称不能为空")
        if not isinstance(sheet.append_prompt_suffix, bool):
            errors.append(f"{sheet.id} append_prompt_suffix 必须是布尔值")
        for item in sheet.items:
            if item.id in item_ids:
                errors.append(f"条目 ID 重复：{item.id}")
            item_ids.add(item.id)
            try:
                validate_category_slug(item.category)
            except ValueError as exc:
                errors.append(f"{item.id} 分类无效：{exc}")
        if not 0 < sheet.margin_ratio < 0.2:
            errors.append(f"{sheet.id} 留白比例应在 0..0.2 之间")
        if not isinstance(sheet.final_size, int) or isinstance(sheet.final_size, bool):
            errors.append(f"{sheet.id} final_size 必须是整数")
        elif not MIN_FINAL_SIZE <= sheet.final_size <= MAX_FINAL_SIZE:
            errors.append(
                f"{sheet.id} final_size={sheet.final_size} 超出 "
                f"{MIN_FINAL_SIZE}..{MAX_FINAL_SIZE}"
            )
        if sheet.logical_size is not None:
            if not isinstance(sheet.logical_size, int) or isinstance(sheet.logical_size, bool):
                errors.append(f"{sheet.id} logical_size 必须是整数或 null")
            elif (
                not MIN_LOGICAL_SIZE <= sheet.logical_size <= sheet.final_size
                or sheet.final_size % sheet.logical_size != 0
            ):
                errors.append(
                    f"{sheet.id} logical_size 必须在 {MIN_LOGICAL_SIZE}..{sheet.final_size} "
                    "且能整除 final_size"
                )
        if not 4 <= sheet.palette_colors <= 32:
            errors.append(f"{sheet.id} 调色板颜色数应在 4..32 之间")
    if errors:
        raise ValueError("宫格目录校验失败：\n" + "\n".join(errors))


def validate_grid_catalog() -> None:
    """校验内置示例目录。"""

    validate_grid_sheets(GRID_SHEETS)


__all__ = [
    "CONTENT_MODES",
    "DEFAULT_COLUMNS",
    "DEFAULT_FINAL_SIZE",
    "DEFAULT_ROWS",
    "GRID_CELL_COUNT",
    "GRID_COLUMNS",
    "GRID_ROWS",
    "GRID_SHEETS",
    "MAX_FINAL_SIZE",
    "MAX_GRID_AXIS",
    "MIN_FINAL_SIZE",
    "MIN_GRID_AXIS",
    "MIN_LOGICAL_SIZE",
    "MODE_LABELS",
    "REFERENCE_SIZES",
    "GridItemSpec",
    "GridSheetSpec",
    "effective_grid_prompt",
    "grid_geometry_label",
    "grid_quality_warnings",
    "recommend_grid_for_count",
    "suggest_reference_size",
    "validate_grid_catalog",
    "validate_grid_sheets",
]

