"""像素素材使用的语义调色板。"""

from __future__ import annotations

from dataclasses import dataclass

RGBA = tuple[int, int, int, int]


@dataclass(frozen=True)
class Palette:
    """把模板中的语义字符映射为 RGBA 颜色。"""

    name: str
    label: str
    primary: tuple[RGBA, RGBA, RGBA, RGBA, RGBA]  # d, s, m, l, h
    accent: tuple[RGBA, RGBA, RGBA, RGBA]  # a, b, c, g
    secondary: tuple[RGBA, RGBA, RGBA]  # x, y, z
    paper: tuple[RGBA, RGBA, RGBA]  # p, q, r
    outline: RGBA
    white: RGBA

    def as_mapping(self) -> dict[str, RGBA]:
        data: dict[str, RGBA] = {
            ".": (0, 0, 0, 0),
            "o": self.outline,
            "w": self.white,
        }
        for key, value in zip(("d", "s", "m", "l", "h"), self.primary, strict=True):
            data[key] = value
        for key, value in zip(("a", "b", "c", "g"), self.accent, strict=True):
            data[key] = value
        for key, value in zip(("x", "y", "z"), self.secondary, strict=True):
            data[key] = value
        for key, value in zip(("p", "q", "r"), self.paper, strict=True):
            data[key] = value
        return data


def _hex(value: str, alpha: int = 255) -> RGBA:
    value = value.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), alpha)


PAPER: tuple[RGBA, RGBA, RGBA] = (
    _hex("#8f7354"),
    _hex("#d2b87d"),
    _hex("#f4e3b2"),
)

WHITE = _hex("#fff8e8")


THEMES: dict[str, Palette] = {
    "oak": Palette(
        name="oak",
        label="橡木",
        primary=(
            _hex("#4d2f1f"),
            _hex("#76462b"),
            _hex("#a9683b"),
            _hex("#d69a57"),
            _hex("#f3c77a"),
        ),
        accent=(
            _hex("#6b2d31"),
            _hex("#ad4141"),
            _hex("#e87357"),
            _hex("#ffd08a"),
        ),
        secondary=(
            _hex("#4a3020"),
            _hex("#765033"),
            _hex("#b28552"),
        ),
        paper=PAPER,
        outline=_hex("#241a1b"),
        white=WHITE,
    ),
    "copper": Palette(
        name="copper",
        label="铜",
        primary=(
            _hex("#5a3023"),
            _hex("#8c492d"),
            _hex("#c86f3d"),
            _hex("#ee9b5b"),
            _hex("#ffd08c"),
        ),
        accent=(
            _hex("#245c67"),
            _hex("#3d9796"),
            _hex("#72d1bd"),
            _hex("#d5ffe1"),
        ),
        secondary=(
            _hex("#402a23"),
            _hex("#684633"),
            _hex("#9b7149"),
        ),
        paper=PAPER,
        outline=_hex("#251a1b"),
        white=WHITE,
    ),
    "iron": Palette(
        name="iron",
        label="铁",
        primary=(
            _hex("#343b47"),
            _hex("#566170"),
            _hex("#8793a1"),
            _hex("#bdc8d0"),
            _hex("#f0f4ee"),
        ),
        accent=(
            _hex("#6a3024"),
            _hex("#b55335"),
            _hex("#ee8b4c"),
            _hex("#ffe09b"),
        ),
        secondary=(
            _hex("#3c2922"),
            _hex("#624333"),
            _hex("#946a45"),
        ),
        paper=PAPER,
        outline=_hex("#20232b"),
        white=WHITE,
    ),
    "steel": Palette(
        name="steel",
        label="精钢",
        primary=(
            _hex("#263845"),
            _hex("#3f596b"),
            _hex("#66859a"),
            _hex("#9eb9c5"),
            _hex("#e5f2ef"),
        ),
        accent=(
            _hex("#96401f"),
            _hex("#dc6d28"),
            _hex("#ffad45"),
            _hex("#fff1a5"),
        ),
        secondary=(
            _hex("#332b2d"),
            _hex("#584139"),
            _hex("#896a4c"),
        ),
        paper=PAPER,
        outline=_hex("#17252e"),
        white=WHITE,
    ),
    "gold": Palette(
        name="gold",
        label="黄金",
        primary=(
            _hex("#694423"),
            _hex("#a06b24"),
            _hex("#d49a2d"),
            _hex("#f4c94e"),
            _hex("#fff3a1"),
        ),
        accent=(
            _hex("#7c2638"),
            _hex("#c43d4b"),
            _hex("#f36b5f"),
            _hex("#ffe49a"),
        ),
        secondary=(
            _hex("#44273b"),
            _hex("#6e3747"),
            _hex("#a25452"),
        ),
        paper=PAPER,
        outline=_hex("#35231c"),
        white=WHITE,
    ),
    "ember": Palette(
        name="ember",
        label="熔火",
        primary=(
            _hex("#55282b"),
            _hex("#8c3531"),
            _hex("#cf4f35"),
            _hex("#f47a39"),
            _hex("#ffd05b"),
        ),
        accent=(
            _hex("#9a2e20"),
            _hex("#e85926"),
            _hex("#ffad32"),
            _hex("#fff08a"),
        ),
        secondary=(
            _hex("#321f24"),
            _hex("#542d2b"),
            _hex("#8a4730"),
        ),
        paper=PAPER,
        outline=_hex("#26171c"),
        white=_hex("#fff7d6"),
    ),
    "frost": Palette(
        name="frost",
        label="霜晶",
        primary=(
            _hex("#334a67"),
            _hex("#4e7595"),
            _hex("#79afc5"),
            _hex("#b5e4df"),
            _hex("#f2fff3"),
        ),
        accent=(
            _hex("#3e4f92"),
            _hex("#5e83ce"),
            _hex("#8bd4ee"),
            _hex("#e9fff8"),
        ),
        secondary=(
            _hex("#2e3c5a"),
            _hex("#465a7b"),
            _hex("#738ca4"),
        ),
        paper=(
            _hex("#698094"),
            _hex("#a4c5cb"),
            _hex("#e8f5e9"),
        ),
        outline=_hex("#1e2a42"),
        white=_hex("#fbfff7"),
    ),
    "emerald": Palette(
        name="emerald",
        label="翡翠",
        primary=(
            _hex("#1f4a3f"),
            _hex("#2f7254"),
            _hex("#52a861"),
            _hex("#8bd476"),
            _hex("#d6f59b"),
        ),
        accent=(
            _hex("#8b4d26"),
            _hex("#c98235"),
            _hex("#f1bc52"),
            _hex("#fff0a0"),
        ),
        secondary=(
            _hex("#3d2c22"),
            _hex("#624a2d"),
            _hex("#917345"),
        ),
        paper=(
            _hex("#7f7350"),
            _hex("#c4b77a"),
            _hex("#f2e9ae"),
        ),
        outline=_hex("#19312f"),
        white=_hex("#fbffe8"),
    ),
    "arcane": Palette(
        name="arcane",
        label="奥术",
        primary=(
            _hex("#3c3267"),
            _hex("#584d8b"),
            _hex("#7d72bb"),
            _hex("#aea4e4"),
            _hex("#eeeaff"),
        ),
        accent=(
            _hex("#9b4a6d"),
            _hex("#dc6e94"),
            _hex("#ff9dbb"),
            _hex("#ffe2dd"),
        ),
        secondary=(
            _hex("#2c294e"),
            _hex("#494273"),
            _hex("#746aa0"),
        ),
        paper=(
            _hex("#6e5e82"),
            _hex("#b497b9"),
            _hex("#f0d8d7"),
        ),
        outline=_hex("#231f3f"),
        white=_hex("#fff8f2"),
    ),
    "shadow": Palette(
        name="shadow",
        label="暗影",
        primary=(
            _hex("#242735"),
            _hex("#373c50"),
            _hex("#555d75"),
            _hex("#7c859c"),
            _hex("#c8cfda"),
        ),
        accent=(
            _hex("#643153"),
            _hex("#a34372"),
            _hex("#dc6594"),
            _hex("#ffb7ca"),
        ),
        secondary=(
            _hex("#242431"),
            _hex("#3d3a4d"),
            _hex("#62596d"),
        ),
        paper=(
            _hex("#5e5c6b"),
            _hex("#9895a4"),
            _hex("#ddd8d8"),
        ),
        outline=_hex("#151722"),
        white=_hex("#f9f2ee"),
    ),
    "void": Palette(
        name="void",
        label="虚空",
        primary=(
            _hex("#29213e"),
            _hex("#43315f"),
            _hex("#684184"),
            _hex("#a05da8"),
            _hex("#e596c5"),
        ),
        accent=(
            _hex("#26606a"),
            _hex("#3c9a93"),
            _hex("#6cd3b5"),
            _hex("#c5ffe1"),
        ),
        secondary=(
            _hex("#251f38"),
            _hex("#3b3156"),
            _hex("#5d4e7b"),
        ),
        paper=(
            _hex("#665a77"),
            _hex("#a795b7"),
            _hex("#e7d6dd"),
        ),
        outline=_hex("#171426"),
        white=_hex("#fff6f5"),
    ),
    "storm": Palette(
        name="storm",
        label="风暴",
        primary=(
            _hex("#2a3f52"),
            _hex("#3f6078"),
            _hex("#5f8ca3"),
            _hex("#8dbcc7"),
            _hex("#e2f3e7"),
        ),
        accent=(
            _hex("#a56724"),
            _hex("#e6a233"),
            _hex("#ffe067"),
            _hex("#fffbd0"),
        ),
        secondary=(
            _hex("#2c3443"),
            _hex("#455264"),
            _hex("#6c7a83"),
        ),
        paper=(
            _hex("#667882"),
            _hex("#a7bdb8"),
            _hex("#edf1cc"),
        ),
        outline=_hex("#1d2d3c"),
        white=_hex("#fffde9"),
    ),
    "crimson": Palette(
        name="crimson",
        label="赤红",
        primary=(
            _hex("#4b2630"),
            _hex("#77313c"),
            _hex("#ab4047"),
            _hex("#db6559"),
            _hex("#ffc275"),
        ),
        accent=(
            _hex("#8b4b24"),
            _hex("#d08332"),
            _hex("#f4bc48"),
            _hex("#fff09a"),
        ),
        secondary=(
            _hex("#342126"),
            _hex("#573238"),
            _hex("#8c4e46"),
        ),
        paper=(
            _hex("#826956"),
            _hex("#caa77c"),
            _hex("#f3dfb1"),
        ),
        outline=_hex("#25171c"),
        white=_hex("#fff7df"),
    ),
    "nature": Palette(
        name="nature",
        label="自然",
        primary=(
            _hex("#285034"),
            _hex("#3d7543"),
            _hex("#64a451"),
            _hex("#9dce68"),
            _hex("#e4f29a"),
        ),
        accent=(
            _hex("#804729"),
            _hex("#bc7434"),
            _hex("#e4ac48"),
            _hex("#fff39e"),
        ),
        secondary=(
            _hex("#3c2b20"),
            _hex("#60452e"),
            _hex("#916b43"),
        ),
        paper=PAPER,
        outline=_hex("#1d3027"),
        white=_hex("#fbffe8"),
    ),
    "glass": Palette(
        name="glass",
        label="玻璃",
        primary=(
            _hex("#34616b"),
            _hex("#4f8e97"),
            _hex("#7ec0bc"),
            _hex("#bcebdc"),
            _hex("#f4fff2"),
        ),
        accent=(
            _hex("#7b2834"),
            _hex("#c74443"),
            _hex("#ef6c52"),
            _hex("#ffd38a"),
        ),
        secondary=(
            _hex("#4c3327"),
            _hex("#7b5134"),
            _hex("#b57b48"),
        ),
        paper=(
            _hex("#6c8588"),
            _hex("#a7ccc4"),
            _hex("#e8f8e9"),
        ),
        outline=_hex("#20343a"),
        white=_hex("#fffdf2"),
    ),
    "mana": Palette(
        name="mana",
        label="法力",
        primary=(
            _hex("#31556d"),
            _hex("#4b8196"),
            _hex("#74b6bd"),
            _hex("#b0e6d9"),
            _hex("#f0fff3"),
        ),
        accent=(
            _hex("#3b387d"),
            _hex("#5763bd"),
            _hex("#77a0e6"),
            _hex("#d0f1ff"),
        ),
        secondary=(
            _hex("#44342c"),
            _hex("#704d38"),
            _hex("#a7774e"),
        ),
        paper=(
            _hex("#69808d"),
            _hex("#a4c3ca"),
            _hex("#e9f3e4"),
        ),
        outline=_hex("#202f43"),
        white=_hex("#fffdf4"),
    ),
}


def get_theme(name: str) -> Palette:
    """按名称读取主题调色板。"""

    try:
        return THEMES[name]
    except KeyError as exc:
        raise ValueError(f"未知主题：{name}") from exc

