# Pixel Forge Agent Plugin

把 Seedream 3×3 九宫格参考图流水线封装为 Codex 插件。插件源码目录自包含 Python 包、技能入口、项目级 `--plan` 支持、测试、图标和本地 marketplace 清单。

## 插件能力

- 每张模型参考图固定生成 3×3 共 9 个物品，默认使用 1K 分辨率。
- 每张九宫格通过 `final_size` 独立配置 `16×16` 到 `64×64` 正方形输出。
- 同时兼容原生透明 RGBA 与不透明纯色背景。
- 固定三等分裁切，随后执行主体裁切、连通域过滤、有限色量化和目标尺寸 RGBA 输出。
- 自动生成图集、总览图、离线浏览器、`manifest.json` 和参考图哈希记录。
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
  --refs-dir references/seedream-grid `
  --out dist/grid-pixel-assets `
  --workers 2 `
  --force

python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  grid-process `
  --plan .\pixel-forge-plugin\examples\grid-plan.example.json `
  --refs-dir references/custom-grids `
  --out dist/custom-pixel-assets `
  --force

python .\pixel-forge-plugin\skills\pixel-asset-forge\scripts\pixel_assets.py `
  verify dist/grid-pixel-assets
```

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
  grid-build --provider openai --refs-dir references/custom-grids `
  --out dist/custom-pixels --force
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

