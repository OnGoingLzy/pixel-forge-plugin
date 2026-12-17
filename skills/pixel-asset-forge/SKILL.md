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

- 一个物品不调用一次模型。默认一次生成一张 `3×3` 参考图，即 9 个物品。
- 参考图默认请求 1K；1024×1024 三等分后每格约 341 像素，足以输出 `16×16` 至 `64×64`。
- 每张九宫格在 plan 中用 `final_size` 指定正方形输出尺寸，范围 `16..64`；提示词必须写明同一尺寸，例如 `64×64像素`。
- 默认贴合 Ark Seedream 5.5 透明 PNG 参数，但实际供应商、模型、尺寸字段和请求体由模型配置决定。
- 默认套装有 2 张九宫格、18 个物品，武器/装备/物品各 6 个。
- 已有参考图默认复用。只有用户明确要求重新生成时才使用 `--refresh`、`--refresh-refs`。

## 工作流

1. 解析 `<skill-dir>` 为本 `SKILL.md` 所在目录。先运行 `config show` 和 `status`，确认目标尺寸、供应商、模型、Key 状态、已有参考图和新增调用数。
2. 模型配置位于用户级 `~/.pixel-forge/config.json`、项目级 `.pixel-forge/config.json`、`PIXEL_FORGE_CONFIG` 或 `--config`；绝不能修改插件安装缓存中的配置。完整字段见 [references/model-config.md](references/model-config.md)。
3. 用户给出具体主题或 16..64 尺寸时，在项目内创建 `grid-plan.json` 并通过 `--plan` 传入。计划格式见 [references/workflow.md](references/workflow.md)。
4. 在发起付费生图前确认将新增多少张参考图。用户没有授权新增调用时，只处理已有参考图。
5. 缺少参考图时执行一次 `grid-build` 或按图执行 `grid-generate`，默认自动使用 `default_provider`；用户指定其他模型时增加 `--provider <name>`。一条提示词对应一张九宫格；不要为单张失败图静默重试。
6. 生成后查看 `references/contact-sheet.png` 或每张原始九宫格，确认 3×3 排列、物品顺序和格内位置。透明背景与不透明纯色背景都可由处理器兼容；画面错位时优先在 plan 中调整 `cell_index`，需要重新生图时先取得用户授权。
7. 只处理本地参考图时执行 `grid-process`。随后执行 `verify` 并查看 `contact-sheet.png`；发现透明边缘、错误裁切或重复资产时先修代码，不重复调用模型。
8. 汇报最终素材尺寸、参考图、供应商/模型、浏览器、清单和校验结果。

## 命令入口

在所有命令中用已解析的 `<skill-dir>` 替换路径，工作目录保持为用户的素材项目：

```powershell
# 查看内置目录和项目状态
python "<skill-dir>/scripts/pixel_assets.py" config show
python "<skill-dir>/scripts/pixel_assets.py" config init
python "<skill-dir>/scripts/pixel_assets.py" status

# 复用已有参考图，或补生成缺失参考图后构建
python "<skill-dir>/scripts/pixel_assets.py" grid-build `
  --provider ark `
  --refs-dir references/seedream-grid `
  --out dist/grid-pixel-assets `
  --workers 2 `
  --force

# 只处理本地九宫格，不访问网络
python "<skill-dir>/scripts/pixel_assets.py" grid-process `
  --refs-dir references/seedream-grid `
  --out dist/grid-pixel-assets `
  --force

# 使用项目自定义计划
python "<skill-dir>/scripts/pixel_assets.py" grid-process `
  --plan grid-plan.json `
  --refs-dir references/custom-grids `
  --out dist/custom-pixel-assets `
  --force

# 校验输出
python "<skill-dir>/scripts/pixel_assets.py" verify dist/grid-pixel-assets
```

## 提示词与安全检查

- 提示词必须明确：3 列×3 行、等大宫格、每格一个物品、行优先顺序、单色背景或透明背景、Minecraft/指定风格、与 `final_size` 一致的 `N×N像素`、无文字、无水印。
- 模板和失败处理见 [references/prompt-patterns.md](references/prompt-patterns.md)。
- API Key 推荐通过 `api_key_env` 指向的环境变量提供，例如 `ARK_API_KEY`、`OPENAI_API_KEY`、`GEMINI_API_KEY`、`STABILITY_API_KEY`、`REPLICATE_API_TOKEN`。不得把密钥、`Authorization` 头或带签名的下载 URL 写入源码、plan、清单、文档或回复。
- `grid-generate` / `grid-build` 是付费外部操作；`grid-process`、`status`、`verify` 始终离线。

