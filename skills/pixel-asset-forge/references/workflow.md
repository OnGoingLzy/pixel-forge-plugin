# 工作流与项目计划格式

## 目录约定

插件代码位于只读安装目录；素材输入和输出位于用户项目：

```text
<project>/
├─ grid-plan.json
├─ references/
│  └─ seedream-grid/
│     ├─ sheet_a.png
│     ├─ sheet_a.json
│     ├─ sheet_b.png
│     └─ sheet_b.json
└─ dist/
   └─ grid-pixel-assets/
      ├─ sprites/
      ├─ references/
      ├─ sheets/
      ├─ catalog.html
      ├─ contact-sheet.png
      └─ manifest.json
```

## 自定义 `grid-plan.json`

一个 plan 可以包含 1 到多张九宫格。每张必须恰好 9 个物品，且每张保留 3 个武器、3 个装备、3 个物品的均衡分布，便于图集和浏览器分类。

```json
{
  "schema_version": 1,
  "sheets": [
    {
      "id": "desert_artifacts",
      "name": "沙漠秘宝九宫格",
      "english_name": "Desert Artifacts Grid",
      "description": "沙漠主题的 Minecraft 魔法装备。",
      "prompt": "完整中文九宫格提示词，不超过 300 字",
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
          "category": "weapons",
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

`items` 必须补齐到 9 项，`cell_index` 覆盖 0 到 8。映射规则：

```text
0 1 2
3 4 5
6 7 8
```

如果模型改变了某个物品的位置，只需修改 `cell_index` 后重新运行 `grid-process`，不要因此再次调用模型。

## 处理语义

- `prompt`：中文不超过 300 字，必须包含 `3列×3行`、`纯透明背景`、风格、`N×N像素`、`无水印`。
- `final_size`：每张素材的正方形输出边长，必须是 16 到 64 的整数；默认 16。提示词必须包含相同的 `N×N像素`。
- `palette_colors`：常见 10 到 24；默认 12，可用范围 4 到 32。
- `margin_ratio`：主体正方形画布四周留白比例；默认 0.1。
- `add_outline`：是否在量化后补一格深色轮廓；默认 true。
- `outline_hex`：补充轮廓的十六进制颜色。
- `category`：只能是 `weapons`、`equipment`、`items`。

## 生成与复用

- `grid-generate` 只请求缺失的九宫格；已经存在 PNG 和 JSON 的图会复用。
- `--refresh` 或 `--refresh-refs` 会重新请求已有图并产生费用，必须得到明确授权。
- 不透明纯白底会走边界连通色键；原生透明图会直接按 Alpha 处理。
- `grid-process`、`status`、`verify` 不访问网络。
- 模型供应商、模型名称与 Key 不在 plan 中，而由 `~/.pixel-forge/config.json`、项目 `.pixel-forge/config.json` 或 `--config` 管理，详见 [model-config.md](model-config.md)。

