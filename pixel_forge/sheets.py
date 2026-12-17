"""精灵图集、素材总览图与离线浏览器的生成。"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Protocol

from PIL import Image, ImageDraw, ImageFont

from .catalog import (
    AssetSpec,
    resolve_category_colors,
    resolve_category_labels,
)


class SpriteAsset(Protocol):
    """可写入图集与总览图的像素素材接口。"""

    spec: AssetSpec
    image: Image.Image
    logical_width: int
    logical_height: int


SHEET_CELL_SIZE = 64
CATEGORY_COLUMNS = 6
ALL_COLUMNS = 12

CONTACT_BG = "#151512"
CONTACT_PANEL = "#1f1e1a"
CONTACT_CHECK_A = "#292722"
CONTACT_CHECK_B = "#333029"
CONTACT_TEXT = "#f3ead8"
CONTACT_MUTED = "#aaa18f"
CONTACT_LINE = "#3b372f"


def _category_layout(
    rendered_assets: list[SpriteAsset],
    manifest: dict[str, Any] | None = None,
) -> tuple[dict[str, str], list[str], dict[str, str]]:
    observed: list[str] = []
    for rendered in rendered_assets:
        category = rendered.spec.category
        if category not in observed:
            observed.append(category)
    raw_labels = (manifest or {}).get("category_labels")
    raw_colors = (manifest or {}).get("category_colors")
    labels = resolve_category_labels(
        tuple(observed),
        raw_labels if isinstance(raw_labels, dict) else None,
    )
    colors = resolve_category_colors(
        tuple(labels),
        raw_colors if isinstance(raw_colors, dict) else None,
    )
    present = [
        category
        for category in labels
        if any(rendered.spec.category == category for rendered in rendered_assets)
    ]
    return labels, present, colors


def _build_sprite_sheet(
    destination: Path,
    assets: list[SpriteAsset],
    columns: int,
    cell_size: int = SHEET_CELL_SIZE,
) -> dict[str, Any]:
    rows = math.ceil(len(assets) / columns)
    sheet = Image.new("RGBA", (columns * cell_size, rows * cell_size), (0, 0, 0, 0))
    for index, rendered in enumerate(assets):
        column = index % columns
        row = index // columns
        image = rendered.image
        if image.width > cell_size or image.height > cell_size:
            raise ValueError(
                f"素材 {rendered.spec.id} 尺寸 {image.size} 超过图集单元 {cell_size}"
            )
        offset_x = column * cell_size + (cell_size - image.width) // 2
        offset_y = row * cell_size + (cell_size - image.height) // 2
        sheet.alpha_composite(image, (offset_x, offset_y))
    sheet.save(destination, format="PNG", optimize=True)
    return {
        "file": destination.relative_to(destination.parents[1]).as_posix(),
        "cell_size": cell_size,
        "columns": columns,
        "rows": rows,
        "width": sheet.width,
        "height": sheet.height,
        "order": [rendered.spec.id for rendered in assets],
    }


def _load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        Path("C:/Windows/Fonts/msyhbd.ttc" if bold else "C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/simhei.ttf"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
    ]
    for candidate in candidates:
        if candidate.is_file():
            try:
                return ImageFont.truetype(str(candidate), size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def _text_width(
    draw: ImageDraw.ImageDraw,
    text: str,
    font: ImageFont.FreeTypeFont | ImageFont.ImageFont,
) -> int:
    box = draw.textbbox((0, 0), text, font=font)
    return box[2] - box[0]


def _draw_checker(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    size: int = 8,
) -> None:
    left, top, right, bottom = box
    for y in range(top, bottom, size):
        for x in range(left, right, size):
            color = CONTACT_CHECK_A if ((x - left) // size + (y - top) // size) % 2 == 0 else CONTACT_CHECK_B
            draw.rectangle(
                (x, y, min(x + size - 1, right - 1), min(y + size - 1, bottom - 1)),
                fill=color,
            )


def _fit_integer_scale(width: int, height: int, max_width: int, max_height: int) -> int:
    return max(1, min(max_width // width, max_height // height))


def build_contact_sheet(
    destination: Path,
    rendered_assets: list[SpriteAsset],
    category_labels: dict[str, str] | None = None,
    category_colors: dict[str, str] | None = None,
) -> dict[str, Any]:
    """生成带分类、名称与尺寸信息的总览 PNG。"""

    labels, categories, colors = _category_layout(
        rendered_assets,
        {
            "category_labels": category_labels or {},
            "category_colors": category_colors or {},
        },
    )
    columns = 8
    gap = 14
    margin = 48
    card_width = 144
    card_height = 190
    preview_height = 112
    title_height = 128
    category_gap = 30
    total_rows = sum(
        math.ceil(
            sum(
                1
                for rendered in rendered_assets
                if rendered.spec.category == category
            )
            / columns
        )
        for category in categories
    )
    height = (
        title_height
        + total_rows * card_height
        + max(0, total_rows - 1) * gap
        + len(categories) * category_gap
        + margin
        + 36
    )
    width = margin * 2 + columns * card_width + (columns - 1) * gap
    canvas = Image.new("RGB", (width, height), CONTACT_BG)
    draw = ImageDraw.Draw(canvas)

    title_font = _load_font(30, bold=True)
    subtitle_font = _load_font(13)
    heading_font = _load_font(18, bold=True)
    name_font = _load_font(13, bold=True)
    meta_font = _load_font(10)

    draw.text((margin, 28), "PIXEL FORGE", fill=CONTACT_TEXT, font=_load_font(12, bold=True))
    draw.text((margin, 48), "像素素材总览", fill=CONTACT_TEXT, font=title_font)
    subtitle = (
        f"{len(rendered_assets)} 件透明 PNG  ·  {len(categories)} 个分类  ·  "
        "宽高 16–64 px  ·  最近邻像素网格"
    )
    draw.text((margin, 94), subtitle, fill=CONTACT_MUTED, font=subtitle_font)

    # 顶部分类标记；分类很多时只绘制能完整容纳的部分。
    legend_x = width - margin
    for category in reversed(categories):
        label = labels[category]
        accent = colors[category]
        label_width = _text_width(draw, label, subtitle_font)
        if legend_x - label_width - 45 < margin + 360:
            break
        legend_x -= label_width
        draw.text((legend_x, 75), label, fill=CONTACT_TEXT, font=subtitle_font)
        legend_x -= 16
        draw.rectangle((legend_x, 79, legend_x + 7, 86), fill=accent)
        legend_x -= 22

    y = title_height
    for category in categories:
        category_label = labels[category]
        category_assets = [
            rendered
            for rendered in rendered_assets
            if rendered.spec.category == category
        ]
        accent = colors[category]
        draw.rectangle((margin, y + 3, margin + 5, y + 20), fill=accent)
        draw.text(
            (margin + 14, y),
            f"{category_label}  /  {len(category_assets):02d}",
            fill=CONTACT_TEXT,
            font=heading_font,
        )
        draw.line((margin + 150, y + 12, width - margin, y + 12), fill=CONTACT_LINE, width=1)
        y += 34

        for local_index, rendered in enumerate(category_assets):
            column = local_index % columns
            row = local_index // columns
            left = margin + column * (card_width + gap)
            top = y + row * (card_height + gap)
            right = left + card_width
            bottom = top + card_height
            draw.rounded_rectangle(
                (left, top, right, bottom),
                radius=7,
                fill=CONTACT_PANEL,
                outline=CONTACT_LINE,
                width=1,
            )
            preview_box = (left + 6, top + 6, right - 6, top + preview_height)
            _draw_checker(draw, preview_box, size=7)
            draw.rectangle(
                preview_box,
                outline=CONTACT_LINE,
                width=1,
            )
            scale = _fit_integer_scale(
                rendered.image.width,
                rendered.image.height,
                card_width - 24,
                preview_height - 18,
            )
            shown = rendered.image.resize(
                (rendered.image.width * scale, rendered.image.height * scale),
                Image.Resampling.NEAREST,
            )
            px = left + (card_width - shown.width) // 2
            py = top + 6 + (preview_height - 6 - shown.height) // 2
            canvas.paste(shown, (px, py), shown)

            name = rendered.spec.name
            name_y = top + preview_height + 12
            draw.text((left + 10, name_y), name, fill=CONTACT_TEXT, font=name_font)
            draw.ellipse((left + 10, name_y + 27, left + 15, name_y + 32), fill=accent)
            meta = (
                f"{rendered.image.width}×{rendered.image.height}  "
                f"{rendered.spec.id}"
            )
            draw.text((left + 20, name_y + 23), meta, fill=CONTACT_MUTED, font=meta_font)

        rows_in_category = math.ceil(len(category_assets) / columns)
        y += rows_in_category * card_height + max(0, rows_in_category - 1) * gap
        y += category_gap

    footer = "Pixel Forge  ·  RGBA 8-bit  ·  透明背景  ·  最近邻像素输出"
    draw.text((margin, height - 36), footer, fill=CONTACT_MUTED, font=meta_font)
    canvas.save(destination, format="PNG", optimize=True)
    return {
        "file": destination.name,
        "width": canvas.width,
        "height": canvas.height,
    }


def build_sheets_and_preview(
    output: Path,
    rendered_assets: list[SpriteAsset],
    manifest: dict[str, Any],
) -> None:
    """生成分类图集、总图集、总览图和离线浏览器。"""

    from .gallery import write_catalog_html

    sheets_dir = output / "sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    labels, present_categories, colors = _category_layout(
        rendered_assets,
        manifest,
    )
    manifest["category_labels"] = labels
    manifest["category_colors"] = colors
    categories = tuple(present_categories)
    for category in categories:
        subset = [
            rendered
            for rendered in rendered_assets
            if rendered.spec.category == category
        ]
        path = sheets_dir / f"{category}.png"
        manifest["sheets"][category] = _build_sprite_sheet(
            path,
            subset,
            CATEGORY_COLUMNS,
        )
    manifest["sheets"]["all"] = _build_sprite_sheet(
        sheets_dir / "all.png",
        rendered_assets,
        ALL_COLUMNS,
    )

    contact_path = output / "contact-sheet.png"
    contact_meta = build_contact_sheet(
        contact_path,
        rendered_assets,
        labels,
        colors,
    )
    manifest["preview"]["contact_sheet"] = contact_meta["file"]
    manifest["preview"]["contact_sheet_size"] = {
        "width": contact_meta["width"],
        "height": contact_meta["height"],
    }

    catalog_relative = write_catalog_html(output, manifest)
    manifest["preview"]["catalog"] = catalog_relative
    manifest["preview"]["catalog_entry"] = f"{catalog_relative}#overview"

