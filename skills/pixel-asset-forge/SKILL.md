---
name: pixel-asset-forge
description: >
  Generate, crop, process, and verify Minecraft-style 16×16–64×64 pixel item packs
  from Seedream 3×3 grid references. Use for pixel sprite sets, fantasy magic
  items, cost-efficient grid-based image generation, Ark Seedream asset
  workflows, multi-provider image models, or converting 3×3 reference sheets
  into transparent PNG game assets.
metadata:
  short-description: Generate verified 16×16–64×64 sprites from 3×3 grids
---

# Pixel Asset Forge

把生图模型用于参考图创作，把尺寸、透明通道、调色板、裁切和可重复构建交给本地 Python。

## 默认约定

- 一个物品不调用一次模型。默认一次生成一张 `3×3` 参考图，每张可放 `1..9` 个物品；空余格保持未映射即可。
- 参考图默认请求 1K；1024×1024 三等分后每格约 341 像素，足以输出 `16×16` 至 `64×64`。
- 每张九宫格在 plan 中用 `final_size` 指定正方形输出尺寸，范围 `16..64`。提示词可以只写创意描述，插件会按需补齐网格、透明背景、Minecraft 风格、目标尺寸、无文字和无水印等技术约束。
- 默认贴合 Ark Seedream 5.5 透明 PNG 参数，但实际供应商、模型、尺寸字段和请求体由模型配置决定。
- 分类只是组织维度，不限制数量配比；同一计划或统一素材库可以出现任意分布，例如 17 个物品和 1 个装备。也支持通过 `category_labels` 定义 `consumables`、`materials` 等自定义分类。
- 内置示例套装仍为 2 张九宫格、18 个物品，武器/装备/物品各 6 个，但这是预设内容，不是自定义计划的校验门槛。
- 已有参考图默认复用。只有用户明确要求重新生成时才使用 `--refresh`、`--refresh-refs`。
- 同一项目默认使用统一素材库：参考图写入 `references/seedream-grid`，成品写入 `dist/grid-pixel-assets`。多次运行按九宫格 ID 增量更新，并始终重建同一个 `catalog.html`。只有用户明确要求隔离时，才传不同的 `--refs-dir` / `--out`，或用 `--reset` 清空后重建。

## 工作流

1. 解析 `<skill-dir>` 为本 `SKILL.md` 所在目录。先运行 `config show` 和 `status`，确认目标尺寸、供应商、模型、Key 状态、已有参考图和新增调用数。
2. 模型配置位于用户级 `~/.pixel-forge/config.json`、项目级 `.pixel-forge/config.json`、`PIXEL_FORGE_CONFIG` 或 `--config`；绝不能修改插件安装缓存中的配置。完整字段见 [references/model-config.md](references/model-config.md)。
3. 用户给出具体主题或 16..64 尺寸时，在项目内创建计划 JSON 并通过 `--plan` 传入。计划中的每个九宫格 ID、素材 ID 在统一库内必须唯一；每张可配置 1..9 个带唯一 `cell_index` 的物品，分类数量和分类体系均由内容决定。格式见 [references/workflow.md](references/workflow.md)。
4. 默认复用统一参考图目录和统一输出目录；不要仅为区分一次新生成而另建 `--out` 或 `--refs-dir`。只有用户明确要求独立素材库时才隔离存储。
5. 在发起付费生图前确认将新增多少张参考图。用户没有授权新增调用时，只处理已有参考图。
6. 缺少参考图时执行 `grid-build --plan <plan>`，或先 `grid-generate --plan <plan>` 再 `grid-process --plan <plan>`。默认自动使用 `default_provider`；用户指定其他模型时增加 `--provider <name>`。一条提示词对应一张九宫格；不要为单张失败图静默重试。
7. 生成后查看原始九宫格或统一库的 `references/contact-sheet.png`，确认每个已映射格子的物品顺序和格内位置。透明背景与不透明纯色背景都可由处理器兼容；画面错位时优先在 plan 中调整 `cell_index`，需要重新生图时先取得用户授权。
8. 只处理本地参考图时执行 `grid-process --plan <plan>`。随后执行 `verify` 并查看统一库的 `contact-sheet.png`；发现透明边缘、错误裁切或重复资产时先修代码，不重复调用模型。
9. 汇报最终素材尺寸、参考图、供应商/模型、统一浏览器、清单和校验结果。

## 命令入口

在所有命令中用已解析的 `<skill-dir>` 替换路径，工作目录保持为用户的素材项目：

```powershell
# 查看内置目录和项目状态
python "<skill-dir>/scripts/pixel_assets.py" config show
python "<skill-dir>/scripts/pixel_assets.py" config init
python "<skill-dir>/scripts/pixel_assets.py" status

# 默认增量更新项目统一素材库（再次运行其他计划时会保留旧素材）
python "<skill-dir>/scripts/pixel_assets.py" grid-build `
  --plan grid-plan.json `
  --workers 2 `
  --provider ark

# 只处理本地九宫格，不访问网络
python "<skill-dir>/scripts/pixel_assets.py" grid-process `
  --plan grid-plan.json

# 用户明确要求独立素材库时，才使用不同的参考图/输出目录
python "<skill-dir>/scripts/pixel_assets.py" grid-process `
  --plan isolated-plan.json `
  --refs-dir references/isolated-grids `
  --out dist/isolated-pixel-assets

# 明确要求清空当前输出库并只保留当前计划时
python "<skill-dir>/scripts/pixel_assets.py" grid-process `
  --plan grid-plan.json `
  --reset

# 校验输出
python "<skill-dir>/scripts/pixel_assets.py" verify dist/grid-pixel-assets
```

## 提示词与安全检查

- 提示词建议描述主题、每个格子的物品和风格；不存在固定关键字校验。插件会在生图前补齐缺失的 3×3 网格、透明背景、Minecraft 风格、目标像素尺寸、无文字和无水印约束，并把最终生效提示词写入元数据。设置 `append_prompt_suffix: false` 可保留完全原始提示词。
- 模板和失败处理见 [references/prompt-patterns.md](references/prompt-patterns.md)。
- API Key 推荐通过 `api_key_env` 指向的环境变量提供，例如 `ARK_API_KEY`、`OPENAI_API_KEY`、`GEMINI_API_KEY`、`STABILITY_API_KEY`、`REPLICATE_API_TOKEN`。不得把密钥、`Authorization` 头或带签名的下载 URL 写入源码、plan、清单、文档或回复。
- 统一库中不同九宫格不能复用相同素材 ID；同一九宫格 ID 再次处理会替换该九宫格声明的全部素材（最多 9 件）。已有参考图元数据提示词与当前计划生成的生效提示词不一致时会拒绝复用，避免错误套图。
- `grid-generate` / `grid-build` 是付费外部操作；`grid-process`、`status`、`verify` 始终离线。

