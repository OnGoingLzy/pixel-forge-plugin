# 工作流与宫格计划格式

## 项目目录

```text
<project>/
├─ grid-plan.json
├─ references/
│  └─ seedream-grid/
│     ├─ sheet-id.png
│     └─ sheet-id.json
└─ dist/
   └─ grid-pixel-assets/
      ├─ sprites/
      ├─ references/
      ├─ sheets/
      ├─ catalog.html
      ├─ contact-sheet.png
      └─ manifest.json
```

默认沿用同一个项目级统一素材库；不同计划通过唯一 `sheet.id` 增量更新。只有明确需要隔离时才改变 `--refs-dir` / `--out`。

## 计划顶层字段

`schema_version` 固定为 `1`，1.3 的计划继续有效。顶层值可作为每张宫格的默认值。

| 字段 | 说明 | 默认值 |
| --- | --- | --- |
| `columns` / `rows` | 宫格行列，各 1..6 | `3` / `3` |
| `grid_size` | 正方形宫格简写，整数 1..6 或 `"auto"` | 未设置 |
| `auto_grid` | 布尔值；未显式指定行列时按条目数量推荐宫格 | `false` |
| `content_mode` | `sprite`、`scene`、`tile` | `sprite` |
| `final_size` | 最终正方形边长 16..64 | `16` |
| `logical_size` | 逻辑像素边长，必须整除 `final_size`；`null` 表示等于最终尺寸 | `null` |
| `reference_size` | 推荐参考图档位：`1K`、`1.5K`、`2K` | `1K` |
| `style_preset` | 可选风格预设 ID，空字符串表示完全使用提示词 | `""` |
| `palette_colors` | 有限色板颜色数 4..32 | `12` |
| `margin_ratio` | `sprite` 模式主体周围留白 | `0.10` |
| `add_outline` | `sprite` 模式是否自动补外轮廓；scene/tile 忽略 | `true` |
| `outline_hex` | 自动轮廓颜色；默认 `#171622` | 有默认值 |
| `append_prompt_suffix` | 是否补中性技术约束 | `true` |
| `category_labels` | 分类 slug 到显示名称的映射 | 自动生成 |

单张 `sheets[]` 可覆盖以上除 `grid_size` 简写语义相同的字段。

## 内容模式

### `sprite`

- 透明背景，独立主体紧裁切，主体居中并留透明边距。
- 支持透明 RGBA 与不透明纯色背景自动移除。
- 可选有限色板和自动外轮廓。
- 输出 Alpha 只包含 `0/255`。

### `scene`

- 每格是一幅完整正方形画面，保留背景和完整构图。
- 不做主体紧裁切、背景色键移除或自动外轮廓。
- 仅执行逻辑网格缩放、有限色板量化和最近邻输出。
- 输出完全不透明，Alpha 为 `255`。

### `tile`

- 与 scene 一样保留整格内容，但提示词和元数据会强调可无缝平铺。
- 不自动补轮廓，输出完全不透明。

## 宫格与数量

`recommend-grid --count N` 的推荐规则：

| 数量 | 首张宫格 | 建议参考图 |
| --- | --- | --- |
| 1 | 1×1 | 1K |
| 2–4 | 2×2 | 1K |
| 5–9 | 3×3 | 1K |
| 10–16 | 4×4 | 1K |
| 17–25 | 5×5 | 1.5K |
| 26–36 | 6×6 | 2K |
| 37+ | 多张，每张最多 6×6 | 按每张规模 |

1K 参考图的单格分辨率仍然足够输出 64×64，但 5×5/6×6 的主要风险是模型错序、漏画和跨格，而不是像素数量。6×6 应逐行写提示词并在生成后运行 `layout-check`。

## 完整计划示例

```json
{
  "schema_version": 1,
  "grid_size": 2,
  "content_mode": "scene",
  "final_size": 64,
  "logical_size": 32,
  "reference_size": "1K",
  "style_preset": "stardew-valley",
  "palette_colors": 20,
  "add_outline": false,
  "category_labels": {
    "scenes": "像素场景"
  },
  "sheets": [
    {
      "id": "seasonal_cottages",
      "name": "四季小屋",
      "english_name": "Seasonal Cottages",
      "description": "四幅完整像素房屋场景。",
      "prompt": "由 agent 根据 prompt-patterns.md 设计的完整提示词",
      "items": [
        {
          "id": "spring_cottage",
          "name": "春日小屋",
          "english_name": "Spring Cottage",
          "category": "scenes",
          "archetype": "scene",
          "subject": "春日花园小屋",
          "tags": ["春天", "房屋"],
          "cell_index": 0
        }
      ]
    }
  ]
}
```

`items` 必须有 1 到 `columns×rows` 项，`cell_index` 在容量内唯一。未使用的 `cell_index` 视为空单元格；提示词补全会列出已占用位置。

## 映射与布局检查

行优先索引：

```text
0 1 2 ...
3 4 5 ...
...
```

模型顺序有偏差但主体完整时，修改 `cell_index` 后重新运行 `grid-process`，不要重新调用模型。4×4 以上可在处理前后运行：

```powershell
python "<skill-dir>/scripts/pixel_assets.py" layout-check --plan grid-plan.json
```

输出 `O`（已映射且有内容）、`!`（预期但空）、`?`（未映射但有内容）和 `.`（空），并附带 5×5/6×6 密度提示。

## 离线处理与校验

- `grid-generate`：只请求缺失参考图。
- `grid-process`：只读本地参考图，更新统一素材库。
- `status --show-prompts`：显示最终提示词、宫格、模式、尺寸、风格、调用数和库状态。
- `layout-check`：检查占用矩阵、缺失格、额外内容、贴边主体。
- `verify`：校验 PNG、Alpha、尺寸、逻辑缩放、哈希、清单、图集与引用。

