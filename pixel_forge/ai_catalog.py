"""Seedream 参考图与代码后处理素材的声明式目录。"""

from __future__ import annotations

from dataclasses import dataclass

from .catalog import CATEGORY_LABELS

STYLE_SUFFIX = (
    "纯透明背景，正方形画面，只有这一件物体，无文字，无边框，无底座，"
    "无地面，无投影，无人物，无场景，无水印。"
)


@dataclass(frozen=True)
class AIVariantSpec:
    """由单张模型参考图派生出的最终像素素材配置。"""

    id: str
    name: str
    english_name: str
    suffix: str
    suffix_label: str
    final_size: int
    logical_size: int
    palette_colors: int
    add_outline: bool
    sparkles: int
    outline_hex: str
    sparkle_hex: str
    tags: tuple[str, ...]
    description: str

    @property
    def pixel_scale(self) -> int:
        return self.final_size // self.logical_size


@dataclass(frozen=True)
class AIReferenceSpec:
    """一次 Seedream 生图请求及两个代码处理版本。"""

    id: str
    name: str
    english_name: str
    category: str
    archetype: str
    subject: str
    prompt: str
    classic_size: int
    classic_logical: int
    outline_hex: str
    sparkle_hex: str
    tags: tuple[str, ...]
    deluxe_sparkles: int = 2

    @property
    def reference_stem(self) -> str:
        return f"{self.category}_{self.id}"

    def variants(self) -> tuple[AIVariantSpec, AIVariantSpec]:
        classic = AIVariantSpec(
            id=f"{self.id}_classic",
            name=self.name,
            english_name=f"{self.english_name} Classic",
            suffix="classic",
            suffix_label="经典像素",
            final_size=self.classic_size,
            logical_size=self.classic_logical,
            palette_colors=12,
            add_outline=True,
            sparkles=0,
            outline_hex=self.outline_hex,
            sparkle_hex=self.sparkle_hex,
            tags=(*self.tags, "经典像素"),
            description=(
                f"以 Seedream 参考图为基础，经 {self.classic_logical} 像素逻辑网格、"
                f"12 色量化和深色描边处理，输出 {self.classic_size} 像素图标。"
            ),
        )
        deluxe = AIVariantSpec(
            id=f"{self.id}_deluxe",
            name=f"{self.name}·典藏",
            english_name=f"{self.english_name} Deluxe",
            suffix="deluxe",
            suffix_label="典藏像素",
            final_size=64,
            logical_size=32,
            palette_colors=20,
            add_outline=False,
            sparkles=self.deluxe_sparkles,
            outline_hex=self.outline_hex,
            sparkle_hex=self.sparkle_hex,
            tags=(*self.tags, "典藏像素", "64px"),
            description=(
                f"以 Seedream 参考图为基础，经 32 像素逻辑网格、20 色量化、"
                f"最近邻放大和星屑点缀处理，输出 64 像素典藏图标。"
            ),
        )
        return classic, deluxe


AI_CATALOG: tuple[AIReferenceSpec, ...] = (
    AIReferenceSpec(
        id="iron_longsword",
        name="铁脊长剑",
        english_name="Ironbound Longsword",
        category="weapons",
        archetype="sword",
        subject="银蓝色铁脊长剑",
        prompt=(
            "单件游戏物品图标，一把精致的银蓝色铁质阔剑，"
            "泰拉瑞亚与Minecraft高级物品栏像素艺术风格，清晰的阶梯状像素边缘，"
            "粗深色轮廓，有限色板，明亮金属高光，剑身斜向45度，完整居中，"
            "纯透明背景，正方形构图，只有一个物体，无文字，无边框，无底座，"
            "无投影，无人物，无场景，无水印。"
        ),
        classic_size=48,
        classic_logical=24,
        outline_hex="#171927",
        sparkle_hex="#72d7ff",
        tags=("近战", "长剑"),
        deluxe_sparkles=3,
    ),
    AIReferenceSpec(
        id="ember_battleaxe",
        name="熔火战斧",
        english_name="Ember Battleaxe",
        category="weapons",
        archetype="axe",
        subject="熔火战斧",
        prompt=(
            "单件游戏物品图标，一把熔火战斧，深红与黑铁斧刃，橙金色熔岩裂纹，"
            "高级泰拉瑞亚与Minecraft物品栏像素艺术，清晰阶梯状像素边缘，"
            "粗深色外轮廓，有限色板，斧柄从左下到右上斜向45度，斧刃朝左上，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=48,
        classic_logical=24,
        outline_hex="#26151a",
        sparkle_hex="#ff9b3d",
        tags=("近战", "战斧"),
        deluxe_sparkles=3,
    ),
    AIReferenceSpec(
        id="frost_bow",
        name="霜羽长弓",
        english_name="Frostfeather Bow",
        category="weapons",
        archetype="bow",
        subject="霜羽反曲长弓",
        prompt=(
            "单件游戏物品图标，一把霜羽反曲长弓，冰蓝晶石弓臂，浅金色弓弦，"
            "高级泰拉瑞亚与Minecraft物品栏像素艺术，清晰阶梯状像素边缘，"
            "粗深色外轮廓，有限色板，弓身竖直居中，弓弦清晰，没有箭头，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=40,
        classic_logical=20,
        outline_hex="#17233c",
        sparkle_hex="#8de6ff",
        tags=("远程", "长弓"),
        deluxe_sparkles=2,
    ),
    AIReferenceSpec(
        id="void_scythe",
        name="虚空巨镰",
        english_name="Void Reaper Scythe",
        category="weapons",
        archetype="scythe",
        subject="虚空巨镰",
        prompt=(
            "单件游戏物品图标，一把虚空巨镰，暗紫色弯月刀刃，青绿色魂火纹路，"
            "高级泰拉瑞亚与Minecraft物品栏像素艺术，清晰阶梯状像素边缘，"
            "粗深色外轮廓，有限色板，长柄竖直略斜，刀刃朝右展开，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=48,
        classic_logical=24,
        outline_hex="#171329",
        sparkle_hex="#63e4c2",
        tags=("长柄", "镰刀"),
        deluxe_sparkles=3,
    ),
    AIReferenceSpec(
        id="storm_hammer",
        name="风暴雷锤",
        english_name="Stormbreaker Hammer",
        category="weapons",
        archetype="hammer",
        subject="风暴雷锤",
        prompt=(
            "单件游戏物品图标，一把风暴雷锤，蓝钢方形锤头，金色闪电纹和铆钉，"
            "高级泰拉瑞亚与Minecraft物品栏像素艺术，清晰阶梯状像素边缘，"
            "粗深色外轮廓，有限色板，锤柄从左下到右上斜向45度，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=48,
        classic_logical=24,
        outline_hex="#162435",
        sparkle_hex="#ffd85a",
        tags=("近战", "战锤"),
        deluxe_sparkles=3,
    ),
    AIReferenceSpec(
        id="copper_knight_helmet",
        name="铜卫战盔",
        english_name="Copper Knight Helm",
        category="equipment",
        archetype="helmet",
        subject="铜制骑士战盔",
        prompt=(
            "单件游戏装备图标，一顶铜制骑士战盔，红铜甲片与青绿色护目宝石，"
            "高级泰拉瑞亚与Minecraft物品栏像素艺术，清晰阶梯状像素边缘，"
            "粗深色外轮廓，有限色板，正面视角，对称轮廓，没有人物，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=40,
        classic_logical=20,
        outline_hex="#281918",
        sparkle_hex="#73dfc8",
        tags=("头部", "战盔"),
        deluxe_sparkles=2,
    ),
    AIReferenceSpec(
        id="ranger_hood",
        name="林影兜帽",
        english_name="Grove Ranger Hood",
        category="equipment",
        archetype="hood",
        subject="林影游侠兜帽",
        prompt=(
            "单件游戏装备图标，一件林影游侠兜帽，深浅绿色布料，棕色皮革滚边与金色搭扣，"
            "高级泰拉瑞亚与Minecraft物品栏像素艺术，清晰阶梯状像素边缘，"
            "粗深色外轮廓，有限色板，正面视角，没有脸部和人物，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=40,
        classic_logical=20,
        outline_hex="#16291f",
        sparkle_hex="#d6ee77",
        tags=("头部", "兜帽"),
        deluxe_sparkles=2,
    ),
    AIReferenceSpec(
        id="storm_chestplate",
        name="雷霆胸甲",
        english_name="Thunderstorm Cuirass",
        category="equipment",
        archetype="armor",
        subject="雷霆胸甲",
        prompt=(
            "单件游戏装备图标，一件雷霆胸甲，蓝钢肩甲与胸甲，中央金色闪电核心，"
            "高级泰拉瑞亚与Minecraft物品栏像素艺术，清晰阶梯状像素边缘，"
            "粗深色外轮廓，有限色板，正面视角，对称轮廓，没有人物，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=48,
        classic_logical=24,
        outline_hex="#172633",
        sparkle_hex="#ffd85a",
        tags=("身体", "胸甲"),
        deluxe_sparkles=3,
    ),
    AIReferenceSpec(
        id="oak_round_shield",
        name="铁箍橡木盾",
        english_name="Ironbound Oak Shield",
        category="equipment",
        archetype="shield",
        subject="铁箍橡木圆盾",
        prompt=(
            "单件游戏装备图标，一面铁箍橡木圆盾，暖棕木板纹理，"
            "银灰金属包边与红色中心盾钉，高级泰拉瑞亚与Minecraft物品栏像素艺术，"
            "清晰阶梯状像素边缘，粗深色外轮廓，有限色板，正面视角，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=40,
        classic_logical=20,
        outline_hex="#281c18",
        sparkle_hex="#ffb75b",
        tags=("副手", "盾牌"),
        deluxe_sparkles=2,
    ),
    AIReferenceSpec(
        id="starlight_ring",
        name="星辉指环",
        english_name="Starlight Signet Ring",
        category="equipment",
        archetype="ring",
        subject="星辉指环",
        prompt=(
            "单件游戏装备图标，一枚星辉指环，暖金戒托，中央镶嵌蓝紫色星晶，"
            "周围一个小宝石点缀，高级泰拉瑞亚与Minecraft物品栏像素艺术，"
            "清晰阶梯状像素边缘，粗深色外轮廓，有限色板，正面略俯视，没有手，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=32,
        classic_logical=16,
        outline_hex="#20172c",
        sparkle_hex="#9d8cff",
        tags=("饰品", "戒指"),
        deluxe_sparkles=2,
    ),
    AIReferenceSpec(
        id="crimson_potion",
        name="绯红生命药水",
        english_name="Crimson Health Potion",
        category="items",
        archetype="potion",
        subject="绯红生命药水",
        prompt=(
            "单件游戏物品图标，一瓶绯红生命药水，圆肚透明玻璃瓶，鲜红药液，"
            "软木瓶塞与金色瓶肩，高级泰拉瑞亚与Minecraft物品栏像素艺术，"
            "清晰阶梯状像素边缘，粗深色外轮廓，有限色板，正面视角，无标签，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=32,
        classic_logical=16,
        outline_hex="#24191c",
        sparkle_hex="#ff7a69",
        tags=("消耗品", "药水"),
        deluxe_sparkles=2,
    ),
    AIReferenceSpec(
        id="ember_scroll",
        name="火焰魔法卷轴",
        english_name="Ember Spell Scroll",
        category="items",
        archetype="scroll",
        subject="火焰魔法卷轴",
        prompt=(
            "单件游戏物品图标，一卷火焰魔法卷轴，暖色羊皮纸，两端深红木轴，"
            "中央橙红火系符文，高级泰拉瑞亚与Minecraft物品栏像素艺术，"
            "清晰阶梯状像素边缘，粗深色外轮廓，有限色板，横向展开略微卷曲，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=48,
        classic_logical=24,
        outline_hex="#2a1b18",
        sparkle_hex="#ff9a42",
        tags=("消耗品", "卷轴"),
        deluxe_sparkles=2,
    ),
    AIReferenceSpec(
        id="frost_prism",
        name="棱光冰晶",
        english_name="Prismatic Frost Crystal",
        category="items",
        archetype="crystal",
        subject="棱光冰晶",
        prompt=(
            "单件游戏物品图标，一颗棱光冰晶，多切面六边形冰蓝水晶，"
            "白色高光与浅蓝折射面，高级泰拉瑞亚与Minecraft物品栏像素艺术，"
            "清晰阶梯状像素边缘，粗深色外轮廓，有限色板，正面视角，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=32,
        classic_logical=16,
        outline_hex="#17243d",
        sparkle_hex="#9eeeff",
        tags=("材料", "水晶"),
        deluxe_sparkles=3,
    ),
    AIReferenceSpec(
        id="ancient_gold_key",
        name="远古金钥",
        english_name="Ancient Golden Key",
        category="items",
        archetype="key",
        subject="远古金钥",
        prompt=(
            "单件游戏物品图标，一把远古金钥，华丽黄金钥柄，青绿色魔法宝石镶心，"
            "厚实钥齿，高级泰拉瑞亚与Minecraft物品栏像素艺术，"
            "清晰阶梯状像素边缘，粗深色外轮廓，有限色板，钥匙横向略斜，钥齿朝右，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=16,
        classic_logical=16,
        outline_hex="#2c2017",
        sparkle_hex="#6fe3d3",
        tags=("任务", "钥匙"),
        deluxe_sparkles=2,
    ),
    AIReferenceSpec(
        id="starlight_compass",
        name="星辉罗盘",
        english_name="Starlight Compass",
        category="items",
        archetype="compass",
        subject="星辉罗盘",
        prompt=(
            "单件游戏物品图标，一只星辉罗盘，黄铜圆形外壳，深蓝表盘，"
            "明亮金色指针与四角星标记，高级泰拉瑞亚与Minecraft物品栏像素艺术，"
            "清晰阶梯状像素边缘，粗深色外轮廓，有限色板，正面视角，没有文字和数字，"
            "完整居中，" + STYLE_SUFFIX
        ),
        classic_size=40,
        classic_logical=20,
        outline_hex="#2c2418",
        sparkle_hex="#ffd85a",
        tags=("工具", "罗盘"),
        deluxe_sparkles=2,
    ),
)


def validate_ai_catalog() -> None:
    """校验 AI 目录的 ID、提示词长度、分类与尺寸约定。"""

    errors: list[str] = []
    seen_refs: set[str] = set()
    seen_assets: set[str] = set()
    for ref in AI_CATALOG:
        if ref.id in seen_refs:
            errors.append(f"参考图 ID 重复：{ref.id}")
        seen_refs.add(ref.id)
        if ref.category not in CATEGORY_LABELS:
            errors.append(f"{ref.id} 使用未知分类：{ref.category}")
        if len(ref.prompt) > 300:
            errors.append(f"{ref.id} 提示词 {len(ref.prompt)} 字，超过 300 字上限")
        if "纯透明背景" not in ref.prompt or "无水印" not in ref.prompt:
            errors.append(f"{ref.id} 提示词缺少透明背景或无水印约束")
        for variant in ref.variants():
            if variant.id in seen_assets:
                errors.append(f"处理素材 ID 重复：{variant.id}")
            seen_assets.add(variant.id)
            if variant.final_size % variant.logical_size != 0:
                errors.append(f"{variant.id} 输出尺寸不能被逻辑网格整除")
            if not 16 <= variant.final_size <= 64:
                errors.append(f"{variant.id} 输出尺寸 {variant.final_size} 超出 16..64")
            if variant.pixel_scale not in {1, 2}:
                errors.append(f"{variant.id} 缩放倍率应为 1 或 2")
    if errors:
        raise ValueError("AI 目录校验失败：\n" + "\n".join(errors))


__all__ = [
    "AI_CATALOG",
    "AIReferenceSpec",
    "AIVariantSpec",
    "STYLE_SUFFIX",
    "validate_ai_catalog",
]

