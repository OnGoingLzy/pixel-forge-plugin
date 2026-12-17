"""3×3 九宫格 Seedream 参考图与 16×16 魔法物品目录。"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .catalog import validate_category_slug

GRID_COLUMNS = 3
GRID_ROWS = 3
GRID_CELL_COUNT = GRID_COLUMNS * GRID_ROWS
MIN_FINAL_SIZE = 16
MAX_FINAL_SIZE = 64
DEFAULT_FINAL_SIZE = 16


@dataclass(frozen=True)
class GridItemSpec:
    """九宫格中的一个物品及其行列映射。"""

    id: str
    name: str
    english_name: str
    category: str
    archetype: str
    subject: str
    tags: tuple[str, ...]
    cell_index: int

    @property
    def row(self) -> int:
        return self.cell_index // GRID_COLUMNS

    @property
    def column(self) -> int:
        return self.cell_index % GRID_COLUMNS


@dataclass(frozen=True)
class GridSheetSpec:
    """一次 Seedream 调用生成的 3×3 九宫格参考图。"""

    id: str
    name: str
    english_name: str
    description: str
    prompt: str
    items: tuple[GridItemSpec, ...]
    outline_hex: str = "#171622"
    palette_colors: int = 12
    margin_ratio: float = 0.10
    add_outline: bool = True
    final_size: int = DEFAULT_FINAL_SIZE
    category_labels: tuple[tuple[str, str], ...] = ()
    append_prompt_suffix: bool = True

    def category_label_map(self) -> dict[str, str]:
        return dict(self.category_labels)


def _has_grid_geometry(prompt: str) -> bool:
    normalized = re.sub(r"\s+", "", prompt).lower()
    if "九宫格" in normalized:
        return True
    if "3列" in normalized and "3行" in normalized:
        return True
    if "三列" in normalized and "三行" in normalized:
        return True
    return any(marker in normalized for marker in ("3×3", "3x3", "3*3"))


def effective_grid_prompt(sheet: GridSheetSpec) -> str:
    """按需补齐生图技术约束，保留用户的创意描述原文。"""

    prompt = sheet.prompt.strip()
    if not sheet.append_prompt_suffix:
        return prompt
    normalized = re.sub(r"\s+", "", prompt).lower()
    clauses: list[str] = []
    if not _has_grid_geometry(prompt):
        clauses.append(
            f"画面为{GRID_COLUMNS}列×{GRID_ROWS}行九宫格，"
            "每格只放一个独立物品且不跨格"
        )
    if not any(
        marker in normalized
        for marker in ("透明背景", "透明底", "transparentbackground")
    ):
        clauses.append("纯透明背景")
    if "minecraft" not in normalized:
        clauses.append("Minecraft风格像素图标")
    size = sheet.final_size
    size_markers = (
        f"{size}×{size}",
        f"{size}x{size}",
        f"{size}*{size}",
    )
    if not any(marker in normalized for marker in size_markers):
        clauses.append(f"目标{size}×{size}像素点阵")
    if "无文字" not in normalized and "notext" not in normalized:
        clauses.append("无文字")
    if "无水印" not in normalized and "nowatermark" not in normalized:
        clauses.append("无水印")
    if not clauses:
        return prompt
    return prompt.rstrip() + " 技术约束：" + "；".join(clauses) + "。"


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
    ),
)


def validate_grid_sheets(sheets: tuple[GridSheetSpec, ...]) -> None:
    """校验九宫格的技术结构与映射；不限制内容分类配比。"""

    errors: list[str] = []
    if not sheets:
        raise ValueError("九宫格目录不能为空")
    sheet_ids: set[str] = set()
    item_ids: set[str] = set()
    for sheet in sheets:
        if sheet.id in sheet_ids:
            errors.append(f"九宫格 ID 重复：{sheet.id}")
        sheet_ids.add(sheet.id)
        if not sheet.prompt.strip():
            errors.append(f"{sheet.id} 提示词不能为空")
        if not 1 <= len(sheet.items) <= GRID_CELL_COUNT:
            errors.append(
                f"{sheet.id} 必须包含 1..{GRID_CELL_COUNT} 个物品，"
                f"实际为 {len(sheet.items)}"
            )
        indices = [item.cell_index for item in sheet.items]
        if any(not isinstance(index, int) or isinstance(index, bool) for index in indices):
            errors.append(f"{sheet.id} 的宫格索引必须是整数")
        else:
            if any(index < 0 or index >= GRID_CELL_COUNT for index in indices):
                errors.append(
                    f"{sheet.id} 的宫格索引必须位于 0..{GRID_CELL_COUNT - 1}"
                )
            if len(set(indices)) != len(indices):
                errors.append(f"{sheet.id} 的宫格索引不能重复")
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
                errors.append(f"物品 ID 重复：{item.id}")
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
        if not 4 <= sheet.palette_colors <= 32:
            errors.append(f"{sheet.id} 调色板颜色数应在 4..32 之间")
    if errors:
        raise ValueError("九宫格目录校验失败：\n" + "\n".join(errors))


def validate_grid_catalog() -> None:
    """校验内置 Minecraft 魔法九宫格目录。"""

    validate_grid_sheets(GRID_SHEETS)


__all__ = [
    "DEFAULT_FINAL_SIZE",
    "GRID_CELL_COUNT",
    "GRID_COLUMNS",
    "GRID_ROWS",
    "GRID_SHEETS",
    "MAX_FINAL_SIZE",
    "MIN_FINAL_SIZE",
    "GridItemSpec",
    "GridSheetSpec",
    "effective_grid_prompt",
    "validate_grid_catalog",
    "validate_grid_sheets",
]

