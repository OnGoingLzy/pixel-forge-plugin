# 工作流与项目计划格式

## 目录约定

插件代码位于只读安装目录；素材输入和输出位于用户项目：

```text
<project>/
├─ grid-plan-a.json
├─ grid-plan-b.json
├─ references/
│  └─ seedream-grid/
│     ├─ project_weapons.png / .json
│     ├─ project_equipment.png / .json
│     └─ project_items.png / .json
└─ dist/
   └─ grid-pixel-assets/
      ├─ sprites/
      ├─ references/
      ├─ sheets/
      ├─ catalog.html
      ├─ contact-sheet.png
      └─ manifest.json
```

## 项目级统一素材库

- 同一项目的所有九宫格默认共用 `references/seedream-grid` 和 `dist/grid-pixel-assets`。
- `grid-generate` 只向统一参考图目录补充缺失九宫格；已有同名参考图仅在提示词一致时复用。
- `grid-process` / `grid-build` 默认增量更新统一输出库：新九宫格 ID 追加，同 ID 重新处理时只替换该九宫格声明的素材（1..9 件），其他素材全部保留。
- 每次更新都会基于库内全部素材重建唯一的 `catalog.html`、分类图集、总集和总览图。
- 只有用户明确要求独立素材库时，才传不同的 `--refs-dir` / `--out`。`--reset` 会清空目标输出并仅保留当前计划，属于显式重建操作。
- 统一库内素材 ID 必须唯一；不同九宫格撞 ID 时会拒绝写入且不会破坏已有库。同一九宫格 ID 若要让全新提示词复用，应改用新 ID，或明确使用 `--refresh` / 独立目录。

## 自定义 `grid-plan.json`

一个 plan 可以包含 1 到多张九宫格。每张可配置 `1..9` 个物品，`cell_index` 在 `0..8` 内唯一即可，不要求填满九格。分类没有数量配额，一个计划或统一库可以是任意分布，例如 17 个 `items` 与 1 个 `equipment`。

```json
{
  "schema_version": 1,
  "category_labels": {
    "weapons": "武器",
    "equipment": "装备",
    "items": "物品",
    "consumables": "丹药"
  },
  "sheets": [
    {
      "id": "desert_artifacts",
      "name": "沙漠秘宝九宫格",
      "english_name": "Desert Artifacts Grid",
      "description": "沙漠主题的 Minecraft 魔法装备。",
      "prompt": "沙漠遗迹中的日轮主题修仙法宝，配色鲜明，轮廓清晰。",
      "append_prompt_suffix": true,
      "outline_hex": "#211a15",
      "palette_colors": 12,
      "margin_ratio": 0.1,
      "add_outline": true,
      "final_size": 64,
      "items": [
        {
          "id": "sun_blade",
          "name": "日轮弯刀",
          "english_name": "Sunwheel Blade",
          "category": "consumables",
          "archetype": "sword",
          "subject": "日轮弯刀",
          "tags": ["魔法", "武器"],
          "cell_index": 0
        }
      ]
    }
  ]
}
```

`items` 允许 1 到 9 项；`cell_index` 必须在 `0..8` 内且不能重复。未使用的格子不会生成素材。映射规则：

```text
0 1 2
3 4 5
6 7 8
```

如果模型改变了某个物品的位置，只需修改 `cell_index` 后重新运行 `grid-process`，不要因此再次调用模型。

分类 ID 使用安全的小写 slug（字母、数字、短横线、下划线），显示名称由顶层或单张九宫格的 `category_labels` 提供。`category_labels` 可列出尚未使用的分类，它们会保留在清单元数据中，但浏览器只展示当前有素材的分类。

## 处理语义

- `prompt`：只需描述主题与创意内容。`append_prompt_suffix` 默认 `true`，生图前会按需补齐 3×3 网格、透明背景、Minecraft 风格、目标像素尺寸、无文字和无水印约束；设为 `false` 则原样发送。提示词长度交给具体模型供应商校验。
- `final_size`：每张素材的正方形输出边长，必须是 16 到 64 的整数；默认 16。
- `palette_colors`：常见 10 到 24；默认 12，可用范围 4 到 32。
- `margin_ratio`：主体正方形画布四周留白比例；默认 0.1。
- `add_outline`：是否在量化后补一格深色轮廓；默认 true。
- `outline_hex`：补充轮廓的十六进制颜色。
- `category`：安全的小写分类 slug。`weapons`、`equipment`、`items` 有内置中文名，其他分类可通过 `category_labels` 指定名称；分类数量和配比不限。
- `category_labels`：可选对象，键为分类 slug，值为浏览器、总览图和图集使用的显示名称；顶层定义会应用到全部九宫格，单张九宫格内可覆盖。
- `id`：九宫格 ID 和每个素材 ID 都必须在统一素材库范围内唯一，除非是有意重做同一九宫格。

## 生成与复用

- `grid-generate` 只请求缺失的九宫格；已经存在 PNG 和 JSON 的图会复用。
- `--refresh` 或 `--refresh-refs` 会重新请求已有图并产生费用，必须得到明确授权。
- `grid-process --plan grid-plan-a.json` 与后续 `grid-process --plan grid-plan-b.json` 默认写入同一个 `dist/grid-pixel-assets/catalog.html`。
- `--force` 为旧命令兼容保留，只重建当前计划涉及的九宫格；不再清空其他已入库素材。
- 不透明纯白底会走边界连通色键；原生透明图会直接按 Alpha 处理。
- `grid-process`、`status`、`verify` 不访问网络。
- 模型供应商、模型名称与 Key 不在 plan 中，而由 `~/.pixel-forge/config.json`、项目 `.pixel-forge/config.json` 或 `--config` 管理，详见 [model-config.md](model-config.md)。

## 独立素材库

仅当用户明确要求把某批素材分开时：

```powershell
python "<skill-dir>/scripts/pixel_assets.py" grid-process `
  --plan plan.json `
  --refs-dir references/isolated-grids `
  --out dist/isolated-pixel-assets
```

也可以使用 `--reset` 清空默认输出库，但该操作会移除库内先前素材，必须确认用户确实要求替换。

