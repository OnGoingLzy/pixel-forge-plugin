---
name: pixel-asset-forge
description: >
  Generate, process, and verify user-defined pixel-art images from model grid
  references. Use for pixel icons, sprites, characters, props, scenes,
  illustrations, seamless tiles, asset sheets, or converting reference grids
  into transparent or opaque PNG packs with selectable 1×1–6×6 layouts.
metadata:
  short-description: Generate verified pixel art from configurable model grids
---

# Pixel Asset Forge

由用户决定主题、风格、内容和用途；agent 负责把需求设计成高质量提示词与计划；插件负责宫格参考、确定性裁切、像素化、打包和校验。

不要把技能限定为 Minecraft、游戏物品或透明图标。Minecraft 只是可选风格预设之一。

## 关键约定

- `content_mode` 决定处理方式：`sprite` 为透明独立主体，`scene` 为保留背景的完整场景，`tile` 为铺满整格的无缝纹理。
- 房间、建筑、插画、风景等完整构图使用 `scene`；只有用户明确需要透明独立图标时才用 `sprite`。
- 宫格支持 `1×1` 至 `6×6`。用户指定时严格使用；未指定时可运行 `recommend-grid --count N`，不要机械地永远使用 3×3。
- `final_size` 为最终边长 `16..64`；`logical_size` 可制造更大的像素块，例如 `logical_size=16`、`final_size=64` 表示 16×16 逻辑像素放大 4 倍。
- 风格完全来自用户或用户认可的 `style_preset`。插件不会默认添加 Minecraft；`effective_grid_prompt` 只补中性技术约束。
- 风格预设见 [references/style-presets.md](references/style-presets.md)。预设是起点，用户明确指定的风格始终优先。
- 默认沿用项目统一素材库，不要为每次生成随意新建 `--out` / `--refs-dir`。
- 已有参考图默认复用；`--refresh`、`--refresh-refs` 和 `--reset` 都属于高影响操作，执行前必须确认用户意图。

## 工作流

1. 解析 `<skill-dir>` 为本 `SKILL.md` 所在目录。运行 `config show` 与 `status`，确认供应商、模型、Key、已有参考图和输出状态。
2. 把用户请求拆成：交付数量、`content_mode`、宫格、最终尺寸、逻辑网格、风格、每个格子的具体内容。只有缺失信息会显著改变产物时才提问，例如“透明独立房屋”与“带完整背景的房屋插画”。其余情况做保守选择并在计划中明确记录。
3. 运行 `recommend-grid --count N` 辅助选择宫格；若用户指定 4×4、5×5、6×6 或 `grid_size: "auto"`，按用户要求执行。
4. **先阅读 [references/prompt-patterns.md](references/prompt-patterns.md)，由 agent 主动设计提示词。** 不要只复制用户原句，也不要依赖自动后缀代替创作。把风格、材质、配色、构图、逐行内容和必要的模型适配写进 `prompt`。
5. 在项目内创建 `grid-plan.json`。字段、模式、尺寸和示例见 [references/workflow.md](references/workflow.md)。
6. 运行 `status --plan <plan> --show-prompts`，检查最终生效提示词、预计新增调用数和布局提示。发起付费生图前，若新增调用未被用户授权，先确认数量。
7. 缺少参考图时运行 `grid-build` 或 `grid-generate`；已有参考图时只用 `grid-process`。生成后查看原始参考图或 `references/contact-sheet.png`。4×4 以上建议运行 `layout-check`，确认占用矩阵、空格和边界。
8. 发现错位时优先调整 `cell_index` 或使用 `--plan` 重新本地处理；不要未经授权重新生图。生成后运行 `verify` 并查看 `contact-sheet.png`。
9. 汇报内容模式、宫格、逻辑/最终尺寸、风格、供应商/模型、素材数量、浏览器和校验结果。

## 命令入口

以下命令中的 `<skill-dir>` 为当前 `SKILL.md` 所在目录；工作目录保持为用户项目。

```powershell
python "<skill-dir>/scripts/pixel_assets.py" config show
python "<skill-dir>/scripts/pixel_assets.py" recommend-grid --count 20
python "<skill-dir>/scripts/pixel_assets.py" status --plan grid-plan.json --show-prompts

# 生成缺失参考图并增量处理；已有参考图自动复用
python "<skill-dir>/scripts/pixel_assets.py" grid-build `
  --plan grid-plan.json `
  --provider ark

# 仅处理本地参考图，不访问网络
python "<skill-dir>/scripts/pixel_assets.py" grid-process `
  --plan grid-plan.json

# 4×4 至 6×6 密集宫格的离线布局复核
python "<skill-dir>/scripts/pixel_assets.py" layout-check `
  --plan grid-plan.json

# 校验统一素材库
python "<skill-dir>/scripts/pixel_assets.py" verify dist/grid-pixel-assets
```

只有用户明确要求独立素材库时才传不同的 `--refs-dir` / `--out`；只有明确要求清空时才使用 `--reset`。

## 提示词与安全

- 自动提示词补全只是技术安全网。agent 必须阅读 [references/prompt-patterns.md](references/prompt-patterns.md) 并先完成创作性提示词；`append_prompt_suffix: false` 可原样发送完整提示词。
- 提示词不得把所有场景都写成透明、独立物品或 Minecraft 风格。
- 模型配置位置与版本字段见 [references/model-config.md](references/model-config.md)，绝不在插件安装缓存中保存密钥。
- 不得把 API Key、`Authorization` 头或签名下载 URL 写入计划、清单、文档或回复。
- `grid-generate` / `grid-build` 会访问付费接口；`config show`、`recommend-grid`、`status --show-prompts`、`layout-check`、`grid-process`、`verify` 均为离线操作。

