"""可选的像素艺术风格预设；不设置时完全采用用户提示词。"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class StylePreset:
    id: str
    label: str
    prompt_fragment: str
    markers: tuple[str, ...]


STYLE_PRESETS: dict[str, StylePreset] = {
    "minecraft": StylePreset(
        id="minecraft",
        label="Minecraft 方块像素",
        prompt_fragment="Minecraft风格方块像素艺术，方块化轮廓与有限色板",
        markers=("minecraft",),
    ),
    "stardew-valley": StylePreset(
        id="stardew-valley",
        label="星露谷温暖手绘像素",
        prompt_fragment="温暖的手绘16-bit像素农场RPG风格，柔和配色与丰富生活感细节",
        markers=("星露谷", "stardew"),
    ),
    "terraria": StylePreset(
        id="terraria",
        label="泰拉瑞亚物品像素",
        prompt_fragment="泰拉瑞亚式2D物品图标像素艺术，强轮廓、高对比材质高光与有限色板",
        markers=("泰拉瑞亚", "terraria"),
    ),
    "modern-indie-pixel": StylePreset(
        id="modern-indie-pixel",
        label="现代独立游戏像素",
        prompt_fragment="现代独立游戏高精度像素艺术，清晰像素簇、克制色板与讲究光影",
        markers=("独立游戏", "modernindie", "高精度像素"),
    ),
    "isometric-pixel": StylePreset(
        id="isometric-pixel",
        label="等距像素",
        prompt_fragment="等距视角像素艺术，统一轴测网格、干净明暗面与清晰体积",
        markers=("等距", "isometric"),
    ),
    "gameboy": StylePreset(
        id="gameboy",
        label="Game Boy 四阶绿",
        prompt_fragment="Game Boy四阶绿色单色像素风格，低分辨率点阵与克制明暗层次",
        markers=("gameboy", "game boy", "四阶绿"),
    ),
    "handpainted-pixel": StylePreset(
        id="handpainted-pixel",
        label="手绘质感像素插画",
        prompt_fragment="手绘质感像素插画，丰富色阶、细腻像素簇与叙事性构图",
        markers=("手绘像素", "handpainted", "像素插画"),
    ),
    "snes-classic": StylePreset(
        id="snes-classic",
        label="16-bit 主机经典像素",
        prompt_fragment="90年代16-bit主机游戏像素美术，饱和配色、清晰轮廓与明快层次",
        markers=("16-bit主机", "snes", "16bit"),
    ),
}


def get_style_preset(name: str) -> StylePreset | None:
    if not name:
        return None
    try:
        return STYLE_PRESETS[name]
    except KeyError as exc:
        raise ValueError(
            f"未知风格预设：{name}。可选值：{', '.join(sorted(STYLE_PRESETS))}"
        ) from exc


def style_label(name: str) -> str:
    preset = get_style_preset(name)
    return preset.label if preset else ""


__all__ = ["STYLE_PRESETS", "StylePreset", "get_style_preset", "style_label"]

