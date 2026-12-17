# 多生图模型与 API Key 配置

## 1. 配置放在哪里

插件安装后会进入 Codex 插件缓存目录，安装目录只读且升级时会被替换。API Key 和供应商配置必须放在用户目录或项目目录。

配置按以下顺序合并，后者覆盖前者：

1. 内置供应商预设
2. 用户全局配置：`~/.pixel-forge/config.json`
3. 项目配置：`<项目>/.pixel-forge/config.json`
4. 环境变量 `PIXEL_FORGE_CONFIG` 指向的文件
5. 命令行 `--config <path>`

Windows 中 `~` 为用户目录，例如：

```text
C:\Users\<用户名>\.pixel-forge\config.json
```

项目级配置示例：

```text
D:\my-game\.pixel-forge\config.json
```

生成完整模板：

```powershell
python <skill-dir>/scripts/pixel_assets.py config init
python <skill-dir>/scripts/pixel_assets.py config show
```

`config init` 默认写入全局 `~/.pixel-forge/config.json`。创建项目覆盖配置：

```powershell
python <skill-dir>/scripts/pixel_assets.py config init `
  --out .\.pixel-forge\config.json
```

## 2. API Key 推荐方式

配置模板不写入真实密钥，而是使用 `api_key_env` 指向系统环境变量：

```json
{
  "api_key_env": "OPENAI_API_KEY"
}
```

推荐在操作系统中设置：

```powershell
$env:ARK_API_KEY = "<Ark API Key>"
$env:OPENAI_API_KEY = "<OpenAI API Key>"
$env:GEMINI_API_KEY = "<Gemini API Key>"
```

需要长期保存时可写入 Windows 用户环境变量，或者在本地不提交的配置文件中填写 `api_key`。不要提交包含真实 `api_key` 的 `.pixel-forge/config.json`。

## 3. 选择供应商

修改全局或项目配置中的 `default_provider`：

```json
{
  "schema_version": 1,
  "default_provider": "openai"
}
```

或者单次运行指定：

```powershell
python <skill-dir>/scripts/pixel_assets.py grid-build `
  --provider openai `
  --refs-dir references/custom-grids `
  --out dist/custom-pixels `
  --force
```

查看已加载文件和每个供应商的 Key 状态：

```powershell
python <skill-dir>/scripts/pixel_assets.py config show
python <skill-dir>/scripts/pixel_assets.py config show --provider gemini
```

`config show` 只显示 Key 是否已配置，不输出密钥内容。

## 4. 内置供应商

| 名称 | 适配器 | 默认 Key 环境变量 | 说明 |
| --- | --- | --- | --- |
| `ark` | `openai_images` | `ARK_API_KEY` | 默认供应商，Seedream 5.5，`size=1K` |
| `openai` | `openai_images` | `OPENAI_API_KEY` | OpenAI Images API，`1024x1024` |
| `azure_openai` | `openai_images` | `AZURE_OPENAI_API_KEY` | 使用 `api-key` 请求头和部署名 |
| `gemini` | `gemini_images` | `GEMINI_API_KEY` | Gemini `generateContent` 原生图片响应 |
| `stability` | `stability` | `STABILITY_API_KEY` | Stability REST 图像接口 |
| `replicate` | `replicate` | `REPLICATE_API_TOKEN` | 模型预测 + 轮询输出 URL |
| `siliconflow` | `openai_images` | `SILICONFLOW_API_KEY` | 硅基流动图片接口 |
| `together` | `openai_images` | `TOGETHER_API_KEY` | Together 图片接口 |
| `custom_openai` | `openai_images` | `CUSTOM_IMAGE_API_KEY` | 任意 OpenAI Images 兼容网关模板 |

模型名称和部分接口参数会随时间变化，可直接在用户或项目配置中覆盖，不需要修改插件源码。

## 5. 覆盖供应商字段

项目 `.pixel-forge/config.json` 可以只写需要修改的字段，其余字段继续使用内置预设：

```json
{
  "schema_version": 1,
  "default_provider": "openai",
  "providers": {
    "openai": {
      "model": "gpt-image-1",
      "size": "1024x1024",
      "body": {
        "background": "transparent",
        "output_format": "png",
        "quality": "high"
      }
    }
  }
}
```

常用字段：

| 字段 | 作用 |
| --- | --- |
| `type` | `openai_images`、`gemini_images`、`stability` 或 `replicate` |
| `endpoint` | 接口完整 URL 或 Gemini 模型基地址 |
| `model` | 模型 ID、部署名或 Replicate 模型标识 |
| `api_key_env` | 从哪个环境变量读取 Key |
| `api_key` | 可选本地明文 Key，优先级高于 `api_key_env` |
| `api_key_header` | 认证头名，例如 `Authorization`、`api-key` |
| `api_key_prefix` | 认证前缀，例如 `Bearer ` |
| `headers` | 额外 HTTP 请求头，支持 `${ENV_NAME}` |
| `query` | URL 查询参数，支持 `${ENV_NAME}` |
| `size_param` | `openai_images` 尺寸字段名，例如 `size` 或 `image_size` |
| `size` | `1K`、`1024x1024` 等供应商尺寸值 |
| `size_map` | 把流程请求的 `1K` 映射为供应商尺寸值 |
| `body` | 合并到 JSON/form 请求中的供应商参数 |
| `extra_body` | 额外请求参数，优先级高于 `body` |
| `form` | `stability` / `replicate` 专用输入参数 |
| `generation_config` | Gemini `generationConfig` |
| `timeout_seconds` | 单次 HTTP 超时 |
| `max_retries` | 可重试状态下的最大尝试次数 |

## 6. Gemini 示例

```json
{
  "schema_version": 1,
  "default_provider": "gemini",
  "providers": {
    "gemini": {
      "api_key_env": "GEMINI_API_KEY",
      "model": "<你的 Gemini 图片模型 ID>",
      "generation_config": {
        "responseModalities": ["TEXT", "IMAGE"]
      }
    }
  }
}
```

## 7. Replicate 示例

```json
{
  "schema_version": 1,
  "default_provider": "replicate",
  "providers": {
    "replicate": {
      "endpoint": "https://api.replicate.com/v1/models/<owner>/<model>/predictions",
      "model": "<owner>/<model>",
      "api_key_env": "REPLICATE_API_TOKEN",
      "form": {
        "aspect_ratio": "1:1",
        "output_format": "png",
        "num_outputs": 1
      }
    }
  }
}
```

## 8. 任意 OpenAI 兼容供应商

复制 `custom_openai` 或新增一个供应商：

```json
{
  "schema_version": 1,
  "default_provider": "my_gateway",
  "providers": {
    "my_gateway": {
      "type": "openai_images",
      "endpoint": "https://gateway.example/v1/images/generations",
      "model": "my-image-model",
      "api_key_env": "MY_GATEWAY_API_KEY",
      "api_key_header": "Authorization",
      "api_key_prefix": "Bearer ",
      "size_param": "size",
      "size": "1024x1024",
      "body": {
        "response_format": "b64_json"
      }
    }
  }
}
```

这种适配器覆盖 OpenAI Images 协议及其大量兼容实现，是接入新供应商的首选方式。

## 9. 安全约定

- 下载参考图 URL 时不携带认证头，避免 Key 泄露给对象存储域名。
- 清单、参考图元数据、网页和控制台日志不写入 Key 或 `Authorization`。
- 对 408、409、429 和 5xx 进行有限次数指数退避重试。
- 生图前先通过 `status` 或 `config show` 确认供应商、模型、Key 状态和预计调用数。
- `grid-process`、`status`、`verify`、`config show` 不访问网络。

