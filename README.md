# Pixel Forge Agent Plugin

把“模型宫格参考图 → 确定性像素化 → 可验证 PNG 素材库”封装为 Codex / Agent Plugins 插件。

主题、风格、内容和用途由用户决定。插件支持独立图标、精灵、角色、道具、像素房屋、完整场景、插画、无缝纹理等，不再默认限定 Minecraft 或游戏物品。

## 当前能力

- 宫格支持 `1×1` 至 `6×6`，可按数量推荐，也可由用户显式指定 `grid_size`、`columns`、`rows`。
- 三种内容模式：`sprite` 透明独立主体、`scene` 保留背景的完整场景、`tile` 铺满整格的无缝纹理。
- 输出尺寸 `16×16` 至 `64×64`，并支持独立 `logical_size` 制造粗颗粒大像素。
- 可选风格预设，包括 Minecraft、星露谷、泰拉瑞亚、现代独立游戏、等距像素、Game Boy、手绘像素插画和 16-bit 经典像素；留空时完全由用户提示词决定。
- agent 先根据 `prompt-patterns.md` 主动设计提示词；代码只补中性技术约束，不默认注入 Minecraft。
- `recommend-grid` 按素材数量推荐宫格和参考图分辨率。
- `layout-check` 离线生成占用矩阵，检测缺失格、额外内容、贴边主体和 5×5/6×6 风险。
- 统一项目素材库、增量更新、图集、总览、离线浏览器、清单和完整校验。
- 多供应商生图配置：OpenAI Images 兼容接口、Gemini、Stability AI、Replicate 等。

## 目录

```text
pixel-forge-plugin/
├─ .codex-plugin/plugin.json
├─ .agents/plugins/marketplace.json
├─ plugin.json
├─ commands/pixel-forge.toml
├─ pixel_forge/
├─ skills/pixel-asset-forge/
│  ├─ SKILL.md
│  ├─ agents/openai.yaml
│  ├─ references/
│  │  ├─ workflow.md
│  │  ├─ prompt-patterns.md
│  │  ├─ style-presets.md
│  │  └─ model-config.md
│  └─ scripts/pixel_assets.py
├─ examples/
├─ assets/
├─ tests/
└─ README.md
```

## 从 GitHub 安装

支持 `.agents/plugins/marketplace.json` 的 Codex / Agent Plugins 客户端可以直接把仓库作为插件市场：

```powershell
codex plugin marketplace add OnGoingLzy/pixel-forge-plugin
# 或完整 URL
codex plugin marketplace add https://github.com/OnGoingLzy/pixel-forge-plugin.git

codex plugin add pixel-forge@pixel-forge
```

## 本地安装

```powershell
codex plugin marketplace add .\pixel-forge-plugin
codex plugin add pixel-forge@pixel-forge
```

安装后可通过 `$pixel-asset-forge` 或 `/pixel-forge` 调用。

## 典型工作流

1. agent 理解用户的内容、风格、用途和数量。
2. 选择 `sprite`、`scene` 或 `tile`。
3. 使用用户指定宫格，或运行 `recommend-grid`。
4. 阅读技能中的 `prompt-patterns.md`，由 agent 写出完整提示词和 `grid-plan.json`。
5. 运行 `status --show-prompts` 检查最终提示词和预计调用数。
6. 缺少参考图时运行 `grid-build`；已有参考图时只运行 `grid-process`。
7. 4×4 以上运行 `layout-check` 并查看参考图。
8. 运行 `verify` 并汇报成品浏览器和校验结果。

## 直接运行

```powershell
$script = ".\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py"

python $script config init
python $script config show
python $script recommend-grid --count 20
python $script status --plan grid-plan.json --show-prompts
python $script grid-build --plan grid-plan.json --provider ark
python $script grid-process --plan grid-plan.json
python $script layout-check --plan grid-plan.json
python $script verify dist/grid-pixel-assets
```

## 示例计划

- [examples/grid-plan.example.json](examples/grid-plan.example.json)：3×3 Minecraft 魔法物品，64×64。
- [examples/grid-plan-scene.example.json](examples/grid-plan-scene.example.json)：2×2 星露谷式四季房屋场景，32×32 逻辑像素放大到 64×64。
- [examples/grid-plan-tiles.example.json](examples/grid-plan-tiles.example.json)：4×4 独立游戏风地块，16×16 逻辑像素放大到 32×32。

场景示例：

```json
{
  "schema_version": 1,
  "grid_size": 2,
  "content_mode": "scene",
  "final_size": 64,
  "logical_size": 32,
  "style_preset": "stardew-valley",
  "palette_colors": 20,
  "add_outline": false,
  "sheets": [
    {
      "id": "seasonal_cottages",
      "name": "四季小屋",
      "english_name": "Seasonal Cottages",
      "description": "四幅完整像素房屋场景。",
      "prompt": "由 agent 设计的完整提示词",
      "items": [
        {
          "id": "spring_cottage",
          "name": "春日小屋",
          "english_name": "Spring Cottage",
          "category": "scenes",
          "archetype": "scene",
          "tags": ["春天", "房屋"],
          "cell_index": 0
        }
      ]
    }
  ]
}
```

上例只展示 1 个条目；完整 2×2 计划需要 1 到 4 个条目，每项包含唯一 `id`、`name`、`category` 和唯一 `cell_index`。

## 宫格推荐

| 数量 | 首张宫格 | 建议参考图 |
| --- | --- | --- |
| 1 | 1×1 | 1K |
| 2–4 | 2×2 | 1K |
| 5–9 | 3×3 | 1K |
| 10–16 | 4×4 | 1K |
| 17–25 | 5×5 | 1.5K |
| 26–36 | 6×6 | 2K |
| 37+ | 多张 | 按每张规模 |

5×5 和 6×6 的像素分辨率足够，但模型布局难度更高。插件会输出风险提示，并允许用 `layout-check` 先验证占用矩阵。

## 提示词设计

插件不会用自动模板替代 agent 的提示词能力：

- [prompt-patterns.md](skills/pixel-asset-forge/references/prompt-patterns.md) 给出任务拆解、三种模式模板、宫格密度写法、模型适配和失败处理。
- `effective_grid_prompt` 只补缺失的宫格、模式、尺寸、稀疏位置、无文字、无水印等中性约束。
- 默认不添加任何具体游戏风格；设置 `style_preset` 或用户明确描述后才加入风格。
- 完整提示词已由 agent 写好时，可设置 `append_prompt_suffix: false` 原样发送。

## API Key 和模型配置位置

插件安装缓存只读，不要修改 `~/.codex/plugins/cache/...`。配置按以下顺序合并：

1. 内置供应商预设
2. 用户全局：`~/.pixel-forge/config.json`
3. 项目：`<项目>/.pixel-forge/config.json`
4. 环境变量 `PIXEL_FORGE_CONFIG`
5. 命令行 `--config <path>`

推荐把 Key 放在系统环境变量：

```powershell
$env:ARK_API_KEY = "<Ark API Key>"
$env:OPENAI_API_KEY = "<OpenAI API Key>"
$env:GEMINI_API_KEY = "<Gemini API Key>"
$env:STABILITY_API_KEY = "<Stability API Key>"
$env:REPLICATE_API_TOKEN = "<Replicate Token>"
```

初始化配置模板：

```powershell
python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py config init
python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py config show
```

详细字段见 [model-config.md](skills/pixel-asset-forge/references/model-config.md)。

## 统一素材库

同一项目默认使用：

- 参考图：`references/seedream-grid`
- 输出库：`dist/grid-pixel-assets`

多次运行不同计划会按 `sheet.id` 增量更新并重建同一个 `catalog.html`。只有用户明确需要隔离时才传不同的 `--out` / `--refs-dir`；只有明确要求清空时才使用 `--reset`。

## 依赖与安全

- Python 3.10+，依赖 Pillow、NumPy、Requests。
- `config show` 只显示 Key 状态，不输出密钥。
- 参考图下载不携带认证头。
- `recommend-grid`、`status`、`layout-check`、`grid-process`、`verify` 完全离线。
- `grid-generate` / `grid-build` 是付费外部操作。

## 测试

```powershell
Set-Location .\pixel-forge-plugin
python -m unittest discover -s tests -v
```

## 更新日志

### 1.4.0（2026-12-17）

- 将插件与技能定位泛化为用户自定义像素图生成，不再默认限定 Minecraft、游戏物品或透明图标。
- 宫格从固定 3×3 扩展到 1×1–6×6，支持 `grid_size`、`columns`、`rows` 和按数量自动推荐。
- 新增 `sprite`、`scene`、`tile` 三种内容模式，分别处理透明主体、完整场景与无缝纹理。
- 新增 `logical_size`，支持在 16×16–64×64 画布上生成粗颗粒大像素。
- 新增 Minecraft、星露谷、泰拉瑞亚、现代独立游戏、等距像素、Game Boy、手绘像素插画、16-bit 经典像素等可选风格预设。
- 重构 agent 提示词指南，加入按模式模板、宫格密度写法、模型适配和失败处理；自动后缀不再注入 Minecraft。
- 新增 `recommend-grid` 与 `layout-check` 命令，提供宫格/分辨率建议、占用矩阵和错位风险检查。
- 新增 2×2 场景与 4×4 无缝地块示例计划，素材库清单升级为 `schema_version: 4`。
- 保留 1.3.0 计划格式、统一素材库和旧参考图复用兼容。

### 1.3.0

- 解除分类名称和数量配额限制，支持任意自定义分类与 `category_labels`。
- 每张宫格支持 1–9 个稀疏条目映射，不再要求填满所有格子。
- 默认按项目维护统一素材库，多次运行按宫格 ID 增量更新并重建同一个离线浏览器。
- 增加已有参考图提示词一致性检查，避免统一目录中同名参考图错用。

### 1.1.0

- 支持每张宫格独立配置 16×16–64×64 输出尺寸。
- 新增项目级 `grid-plan.json` 与 `--plan` 工作流。
- 新增多供应商模型配置：OpenAI Images 兼容接口、Gemini、Stability AI、Replicate 等。
- 支持用户级与项目级配置覆盖，API Key 推荐通过环境变量提供。

### 1.0.0

- 首次发布 Pixel Forge Codex / Agent Plugins 插件。
- 支持 3×3 模型宫格参考图、确定性裁切、有限色量化、PNG 素材库、图集、离线浏览器和清单校验。

