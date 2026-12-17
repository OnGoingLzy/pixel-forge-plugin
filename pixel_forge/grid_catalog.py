"""3×3 九宫格 Seedream 参考图与 16×16 魔法物品目录。"""

from __future__ import annotations

from dataclasses import dataclass

from .catalog import CATEGORY_LABELS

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
    """校验一组九宫格的数量、物品映射、分类和提示词长度。"""

    errors: list[str] = []
    if not sheets:
        raise ValueError("九宫格目录不能为空")
    sheet_ids: set[str] = set()
    item_ids: set[str] = set()
    for sheet in sheets:
        if sheet.id in sheet_ids:
            errors.append(f"九宫格 ID 重复：{sheet.id}")
        sheet_ids.add(sheet.id)
        if len(sheet.prompt) > 300:
            errors.append(f"{sheet.id} 提示词 {len(sheet.prompt)} 字，超过 300 字")
        size_marker = f"{sheet.final_size}×{sheet.final_size}像素"
        for required in ("3列×3行", "纯透明背景", "Minecraft风格", size_marker, "无水印"):
            if required not in sheet.prompt:
                errors.append(f"{sheet.id} 提示词缺少约束：{required}")
        if len(sheet.items) != GRID_CELL_COUNT:
            errors.append(f"{sheet.id} 必须包含 {GRID_CELL_COUNT} 个物品")
        indices = [item.cell_index for item in sheet.items]
        if sorted(indices) != list(range(GRID_CELL_COUNT)):
            errors.append(f"{sheet.id} 的宫格索引必须覆盖 0..{GRID_CELL_COUNT - 1}")
        category_counts = {key: 0 for key in CATEGORY_LABELS}
        for item in sheet.items:
            if item.id in item_ids:
                errors.append(f"物品 ID 重复：{item.id}")
            item_ids.add(item.id)
            if item.category not in CATEGORY_LABELS:
                errors.append(f"{item.id} 使用未知分类：{item.category}")
            else:
                category_counts[item.category] += 1
        if category_counts != {"weapons": 3, "equipment": 3, "items": 3}:
            errors.append(
                f"{sheet.id} 分类分布应为武器/装备/物品各 3，实际为 {category_counts}"
            )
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
    "validate_grid_catalog",
    "validate_grid_sheets",
]

