# Pixel Forge Agent Plugin

把 Seedream 3×3 九宫格参考图流水线封装为 Codex 插件。插件源码目录自包含 Python 包、技能入口、项目级 `--plan` 支持、测试、图标和本地 marketplace 清单。

## 插件能力

- 每次模型参考图使用一张 3×3 九宫格，每张可声明 1～9 个物品并支持稀疏格映射，默认使用 1K 分辨率。
- 每张九宫格通过 `final_size` 独立配置 `16×16` 到 `64×64` 正方形输出。
- 分类数量和配比完全自由，支持 `consumables`、`materials` 等自定义分类及中文显示名称。
- 提示词只需描述创意内容；生图前会按需补齐网格、透明背景、Minecraft 风格、像素尺寸、无文字和水印等技术约束。
- 同时兼容原生透明 RGBA 与不透明纯色背景。
- 固定三等分裁切，随后执行主体裁切、连通域过滤、有限色量化和目标尺寸 RGBA 输出。
- 自动生成图集、总览图、离线浏览器、`manifest.json` 和参考图哈希记录。
- 同一项目默认维护一个统一素材库：多次执行不同计划会增量合并素材，并重建同一个 `catalog.html`。
- 支持项目级 `grid-plan.json`，自定义主题不需要修改插件安装目录。
- 默认复用已有参考图，避免重复调用生图接口。
- 支持 OpenAI Images 兼容接口、Gemini、Stability AI、Replicate 及任意兼容网关。

## 目录

```text
pixel-forge-plugin/
├─ .codex-plugin/plugin.json       # Codex 插件清单
├─ .agents/plugins/marketplace.json
├─ plugin.json                     # agent-plugins 标准清单
├─ commands/pixel-forge.toml       # 可选斜杠命令
├─ pixel_forge/                    # 自包含 Python 实现
├─ skills/pixel-asset-forge/
│  ├─ SKILL.md
│  ├─ agents/openai.yaml
│  ├─ references/
│  └─ scripts/pixel_assets.py
├─ examples/grid-plan.example.json
├─ assets/
└─ tests/
```

## 从 GitHub 安装

支持 `.agents/plugins/marketplace.json` 的 Codex / Agent Plugins 客户端可以直接把 Git 仓库作为插件市场：

```powershell
codex plugin marketplace add OnGoingLzy/pixel-forge-plugin
# 或完整 URL
codex plugin marketplace add https://github.com/OnGoingLzy/pixel-forge-plugin.git

codex plugin add pixel-forge@pixel-forge
```

## 本地安装

在项目根目录执行：

```powershell
codex plugin marketplace add .\pixel-forge-plugin
codex plugin add pixel-forge@pixel-forge
```

安装后，技能会在用户请求像素物品包、Seedream 九宫格素材或 16×16 Minecraft 图标时自动出现，也可以通过 `$pixel-asset-forge` 明确调用。

## 直接运行

无需先安装插件，也可以直接用技能脚本：

```powershell
$env:ARK_API_KEY = "<你的 Ark API Key>"

python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  config init

python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  config show

python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  status

python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  grid-build `
  --plan .\grid-plan-a.json `
  --workers 2

# 无需切换输出目录；第二个计划会增量合并，并保留第一套素材
python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  grid-build `
  --plan .\grid-plan-b.json `
  --workers 2

python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  verify dist/grid-pixel-assets
```

## 项目级统一素材库

默认情况下，同一项目只使用一套共享存储和一个离线分类浏览器：

```text
<项目>/
├─ references/seedream-grid/       # 所有九宫格参考图与元数据
└─ dist/grid-pixel-assets/
   ├─ sprites/                     # 所有分类素材
   ├─ references/grids/            # 已入库参考图
   ├─ sheets/                      # 分类图集与总图集
   ├─ catalog.html                 # 唯一离线分类浏览器
   ├─ contact-sheet.png            # 全部成品总览
   └─ manifest.json                # 统一库清单
```

- 每次 `grid-process` 或 `grid-build` 默认按九宫格 ID 增量更新；不必再传 `--out` 或 `--force`。
- 新九宫格 ID 会追加到现有素材库；整库的分类图集、总览图、`catalog.html` 和清单会自动重建。
- 同一九宫格 ID 再次处理时，只替换该九宫格声明的素材，其他九宫格继续保留。
- 不同九宫格出现重复素材 ID 时会在写入前报错，已有素材库保持不变。
- 已有参考图的提示词与当前计划不一致时会拒绝复用，避免统一参考图目录中的同名文件串图。
- 输出先在暂存目录完整构建并通过校验，再替换当前统一库；中途失败不会破坏旧库。

只有明确需要隔离素材时，才使用不同的路径：

```powershell
python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  grid-process `
  --plan .\isolated-plan.json `
  --refs-dir references/isolated-grids `
  --out dist/isolated-pixel-assets
```

`grid-process --reset` / `grid-build --reset` 会明确清空目标输出库并只生成当前计划；日常追加素材不需要使用它。

## 灵活计划约束

自定义计划不再要求每张九宫格固定“3 武器 + 3 装备 + 3 物品”。例如两张九宫格共 18 件素材时，可以直接配置为 17 个物品和 1 个装备，也可以只声明其中几格：

```json
{
  "schema_version": 1,
  "category_labels": {
    "consumables": "丹药",
    "materials": "材料"
  },
  "sheets": [
    {
      "id": "pills",
      "name": "丹药九宫格",
      "english_name": "Pills Grid",
      "description": "两枚炼丹主题物品。",
      "prompt": "绘制两枚修仙丹药，金色与青玉色，轮廓清晰。",
      "append_prompt_suffix": true,
      "outline_hex": "#17131f",
      "palette_colors": 16,
      "margin_ratio": 0.08,
      "add_outline": true,
      "final_size": 32,
      "items": [
        {
          "id": "foundation_pill",
          "name": "筑基丹",
          "english_name": "Foundation Pill",
          "category": "consumables",
          "archetype": "pill",
          "tags": ["修仙", "丹药"],
          "cell_index": 0
        },
        {
          "id": "spirit_pill",
          "name": "聚灵丹",
          "english_name": "Spirit Pill",
          "category": "consumables",
          "archetype": "pill",
          "tags": ["修仙", "丹药"],
          "cell_index": 4
        }
      ]
    }
  ]
}
```

- 每张 `items` 允许 1～9 项，`cell_index` 在 `0..8` 内唯一即可，不必填满九格。
- 类别只作为分组和筛选维度，允许任意数量配比；不要求任何内置分类必须出现。
- 分类 ID 使用小写字母、数字、短横线和下划线；显示名称通过顶层或单张九宫格的 `category_labels` 配置。
- 自定义分类会同步出现在 `sprites/`、`sheets/`、总览图、清单和 `catalog.html` 的筛选项中。
- `append_prompt_suffix: false` 可关闭自动技术约束补齐；提示词长度改由实际模型供应商限制。

## API Key 和模型配置位置

插件安装缓存只读，不要修改 `~/.codex/plugins/cache/...` 内的文件。模型配置按以下顺序合并：

1. 内置供应商预设
2. 用户全局：`~/.pixel-forge/config.json`，Windows 为 `%USERPROFILE%\.pixel-forge\config.json`
3. 当前项目：`<项目>/.pixel-forge/config.json`
4. 环境变量 `PIXEL_FORGE_CONFIG` 指向的 JSON
5. 命令行 `--config <path>`

推荐把 Key 保存在系统环境变量，让配置中的 `api_key_env` 指向它：

```powershell
$env:ARK_API_KEY = "<Ark API Key>"
$env:OPENAI_API_KEY = "<OpenAI API Key>"
$env:GEMINI_API_KEY = "<Gemini API Key>"
$env:STABILITY_API_KEY = "<Stability API Key>"
$env:REPLICATE_API_TOKEN = "<Replicate Token>"
```

初始化不含真实密钥的完整配置模板：

```powershell
python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  config init
```

切换到 OpenAI：

```powershell
$env:OPENAI_API_KEY = "<OpenAI API Key>"
python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  grid-build --provider openai --plan .\grid-plan.json
```

项目级 `.pixel-forge/config.json` 示例：

```json
{
  "schema_version": 1,
  "default_provider": "openai",
  "providers": {
    "openai": {
      "model": "gpt-image-1",
      "api_key_env": "OPENAI_API_KEY",
      "size": "1024x1024"
    }
  }
}
```

完整适配器字段、Azure/Gemini/Stability/Replicate/兼容网关示例见技能参考文档 [skills/pixel-asset-forge/references/model-config.md](skills/pixel-asset-forge/references/model-config.md)。

## 依赖与安全

- Python 3.10+，依赖 Pillow、NumPy、Requests。
- API Key 默认从 `api_key_env` 指定的环境变量读取，`config show` 只显示“已配置/未配置”。
- 下载参考图 URL 时不携带 `Authorization` 头。
- `grid-process`、`status`、`verify` 完全离线。
- 重新生成参考图必须显式传入 `--refresh` 或 `--refresh-refs`。

## 测试

```powershell
Set-Location .\pixel-forge-plugin
python -m unittest discover -s tests -v
```

