"""多供应商生图模型配置、密钥解析与安全展示。"""

from __future__ import annotations

import copy
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

CONFIG_SCHEMA_VERSION = 1
SUPPORTED_ADAPTERS = {
    "openai_images",
    "gemini_images",
    "stability",
    "replicate",
}
PROVIDER_ALIASES = {
    "volcengine-ark": "ark",
    "azure": "azure_openai",
    "google": "gemini",
    "stability-ai": "stability",
}
ENV_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class ModelConfigError(RuntimeError):
    """模型配置或密钥不可用时抛出的异常。"""


DEFAULT_CONFIG: dict[str, Any] = {
    "schema_version": CONFIG_SCHEMA_VERSION,
    "default_provider": "ark",
    "providers": {
        "ark": {
            "type": "openai_images",
            "endpoint": "https://ark.cn-beijing.volces.com/api/v3/images/generations",
            "model": "doubao-seedream-5-5-261028",
            "api_key_env": "ARK_API_KEY",
            "api_key_header": "Authorization",
            "api_key_prefix": "Bearer ",
            "size_param": "size",
            "size": "1K",
            "body": {
                "response_format": "url",
                "output_format": "png",
                "background": "transparent",
                "stream": False,
                "watermark": False,
            },
        },
        "openai": {
            "type": "openai_images",
            "endpoint": "https://api.openai.com/v1/images/generations",
            "model": "gpt-image-1",
            "api_key_env": "OPENAI_API_KEY",
            "api_key_header": "Authorization",
            "api_key_prefix": "Bearer ",
            "size_param": "size",
            "size": "1024x1024",
            "body": {
                "background": "transparent",
                "output_format": "png",
                "quality": "high",
            },
        },
        "azure_openai": {
            "type": "openai_images",
            "endpoint": "${AZURE_OPENAI_IMAGE_ENDPOINT}",
            "model": "${AZURE_OPENAI_IMAGE_DEPLOYMENT}",
            "api_key_env": "AZURE_OPENAI_API_KEY",
            "api_key_header": "api-key",
            "api_key_prefix": "",
            "query": {
                "api-version": "2025-04-01-preview",
            },
            "size_param": "size",
            "size": "1024x1024",
            "body": {
                "background": "transparent",
                "output_format": "png",
                "quality": "high",
            },
        },
        "gemini": {
            "type": "gemini_images",
            "endpoint": "https://generativelanguage.googleapis.com/v1beta/models",
            "model": "gemini-2.5-flash-image-preview",
            "api_key_env": "GEMINI_API_KEY",
            "api_key_header": "x-goog-api-key",
            "api_key_prefix": "",
            "generation_config": {
                "responseModalities": ["TEXT", "IMAGE"],
            },
            "body": {},
        },
        "stability": {
            "type": "stability",
            "endpoint": "https://api.stability.ai/v2beta/stable-image/generate/core",
            "model": "stable-image-core",
            "api_key_env": "STABILITY_API_KEY",
            "api_key_header": "Authorization",
            "api_key_prefix": "Bearer ",
            "form": {
                "aspect_ratio": "1:1",
                "output_format": "png",
            },
            "body": {},
        },
        "replicate": {
            "type": "replicate",
            "endpoint": "https://api.replicate.com/v1/models/black-forest-labs/flux-schnell/predictions",
            "model": "black-forest-labs/flux-schnell",
            "api_key_env": "REPLICATE_API_TOKEN",
            "api_key_header": "Authorization",
            "api_key_prefix": "Bearer ",
            "form": {
                "aspect_ratio": "1:1",
                "output_format": "png",
                "num_outputs": 1,
            },
            "body": {},
            "poll_timeout_seconds": 180,
        },
        "siliconflow": {
            "type": "openai_images",
            "endpoint": "https://api.siliconflow.cn/v1/images/generations",
            "model": "black-forest-labs/FLUX.1-schnell",
            "api_key_env": "SILICONFLOW_API_KEY",
            "api_key_header": "Authorization",
            "api_key_prefix": "Bearer ",
            "size_param": "image_size",
            "size": "1024x1024",
            "body": {
                "batch_size": 1,
            },
        },
        "together": {
            "type": "openai_images",
            "endpoint": "https://api.together.xyz/v1/images/generations",
            "model": "black-forest-labs/FLUX.1-schnell",
            "api_key_env": "TOGETHER_API_KEY",
            "api_key_header": "Authorization",
            "api_key_prefix": "Bearer ",
            "size_param": "",
            "size": "",
            "body": {
                "width": 1024,
                "height": 1024,
                "response_format": "b64_json",
            },
        },
        "custom_openai": {
            "type": "openai_images",
            "endpoint": "",
            "model": "",
            "api_key_env": "CUSTOM_IMAGE_API_KEY",
            "api_key_header": "Authorization",
            "api_key_prefix": "Bearer ",
            "size_param": "size",
            "size": "1024x1024",
            "body": {
                "response_format": "b64_json",
            },
        },
    },
}


@dataclass(frozen=True)
class ProviderConfig:
    """已解析密钥和默认值后的单个生图供应商配置。"""

    name: str
    type: str
    endpoint: str
    model: str
    api_key: str = field(repr=False)
    api_key_env: str
    api_key_header: str
    api_key_prefix: str
    headers: dict[str, str] = field(default_factory=dict)
    query: dict[str, Any] = field(default_factory=dict)
    size_param: str = "size"
    size: str = ""
    size_map: dict[str, str] = field(default_factory=dict)
    body: dict[str, Any] = field(default_factory=dict)
    extra_body: dict[str, Any] = field(default_factory=dict)
    form: dict[str, Any] = field(default_factory=dict)
    generation_config: dict[str, Any] = field(default_factory=dict)
    timeout_seconds: int = 180
    poll_timeout_seconds: int = 180
    max_retries: int = 3
    max_prompt_chars: int = 300
    enabled: bool = True

    @property
    def key_configured(self) -> bool:
        return bool(self.api_key)

    @property
    def needs_endpoint_and_model(self) -> bool:
        return self.type in {"openai_images", "gemini_images", "replicate"}

    def public_summary(self) -> dict[str, Any]:
        """返回可打印或存入清单的脱敏配置。"""

        return {
            "name": self.name,
            "type": self.type,
            "endpoint": self.endpoint,
            "model": self.model,
            "api_key_env": self.api_key_env,
            "api_key_configured": self.key_configured,
            "enabled": self.enabled,
        }


@dataclass(frozen=True)
class ModelConfig:
    """合并全局、项目、环境和显式配置后的结果。"""

    default_provider: str
    providers: dict[str, ProviderConfig]
    source_files: tuple[str, ...]


def default_user_config_path() -> Path:
    return Path.home() / ".pixel-forge" / "config.json"


def project_config_path(cwd: str | Path | None = None) -> Path:
    return Path(cwd or Path.cwd()) / ".pixel-forge" / "config.json"


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def _expand_env(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: _expand_env(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_expand_env(item) for item in value]
    if isinstance(value, str):
        return ENV_PATTERN.sub(
            lambda match: os.environ.get(match.group(1), ""),
            value,
        )
    return value


def _read_json_object(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ModelConfigError(f"无法读取模型配置：{path}：{exc}") from exc
    except json.JSONDecodeError as exc:
        raise ModelConfigError(f"模型配置不是合法 JSON：{path}：{exc}") from exc
    if not isinstance(data, dict):
        raise ModelConfigError(f"模型配置顶层必须是对象：{path}")
    return data


def _provider_config(name: str, raw: dict[str, Any]) -> ProviderConfig:
    adapter = str(raw.get("type") or "openai_images")
    if adapter not in SUPPORTED_ADAPTERS:
        raise ModelConfigError(
            f"供应商 {name} 使用不支持的适配器 {adapter}；"
            f"可选值：{', '.join(sorted(SUPPORTED_ADAPTERS))}"
        )
    env_name = str(raw.get("api_key_env") or "")
    explicit_key = str(raw.get("api_key") or "")
    api_key = explicit_key.strip() or os.environ.get(env_name, "").strip()
    headers = raw.get("headers") or {}
    query = raw.get("query") or {}
    for field_name, value in (("headers", headers), ("query", query)):
        if not isinstance(value, dict):
            raise ModelConfigError(f"供应商 {name}.{field_name} 必须是对象")
    headers = {str(key): str(value) for key, value in headers.items()}
    size_map = raw.get("size_map") or {}
    if not isinstance(size_map, dict):
        raise ModelConfigError(f"供应商 {name}.size_map 必须是对象")
    return ProviderConfig(
        name=name,
        type=adapter,
        endpoint=str(raw.get("endpoint") or "").strip(),
        model=str(raw.get("model") or "").strip(),
        api_key=api_key,
        api_key_env=env_name,
        api_key_header=str(raw.get("api_key_header") or "Authorization"),
        api_key_prefix=str(raw.get("api_key_prefix") or ""),
        headers=headers,
        query=dict(query),
        size_param=str(raw.get("size_param", "size")),
        size=str(raw.get("size") or ""),
        size_map={str(key): str(value) for key, value in size_map.items()},
        body=dict(raw.get("body") or {}),
        extra_body=dict(raw.get("extra_body") or {}),
        form=dict(raw.get("form") or {}),
        generation_config=dict(raw.get("generation_config") or {}),
        timeout_seconds=int(raw.get("timeout_seconds", 180)),
        poll_timeout_seconds=int(raw.get("poll_timeout_seconds", 180)),
        max_retries=max(1, int(raw.get("max_retries", 3))),
        max_prompt_chars=max(1, int(raw.get("max_prompt_chars", 300))),
        enabled=bool(raw.get("enabled", True)),
    )


def load_model_config(
    config_path: str | Path | None = None,
    *,
    cwd: str | Path | None = None,
) -> ModelConfig:
    """按全局、项目、环境变量、显式路径顺序合并配置。"""

    merged = copy.deepcopy(DEFAULT_CONFIG)
    loaded_paths: list[Path] = []

    candidates: list[tuple[Path, bool]] = [(default_user_config_path(), False)]
    candidates.append((project_config_path(cwd), False))
    env_path = os.environ.get("PIXEL_FORGE_CONFIG", "").strip()
    if env_path:
        candidates.append((Path(env_path).expanduser(), True))
    if config_path:
        candidates.append((Path(config_path).expanduser(), True))

    seen: set[Path] = set()
    for path, required in candidates:
        resolved = path.resolve()
        if resolved in seen:
            continue
        seen.add(resolved)
        if not resolved.is_file():
            if required:
                raise ModelConfigError(f"指定的模型配置文件不存在：{resolved}")
            continue
        data = _read_json_object(resolved)
        if data.get("schema_version", CONFIG_SCHEMA_VERSION) != CONFIG_SCHEMA_VERSION:
            raise ModelConfigError(
                f"模型配置 schema_version 必须为 {CONFIG_SCHEMA_VERSION}：{resolved}"
            )
        merged = _deep_merge(merged, data)
        loaded_paths.append(resolved)

    expanded = _expand_env(merged)
    raw_providers = expanded.get("providers")
    if not isinstance(raw_providers, dict) or not raw_providers:
        raise ModelConfigError("模型配置必须包含非空 providers 对象")
    providers: dict[str, ProviderConfig] = {}
    for name, raw in raw_providers.items():
        if not isinstance(raw, dict):
            raise ModelConfigError(f"providers.{name} 必须是对象")
        providers[str(name)] = _provider_config(str(name), raw)
    default_provider = str(expanded.get("default_provider") or "ark")
    if default_provider not in providers:
        raise ModelConfigError(
            f"default_provider={default_provider} 不在 providers 中："
            f"{', '.join(sorted(providers))}"
        )
    return ModelConfig(
        default_provider=default_provider,
        providers=providers,
        source_files=tuple(str(path) for path in loaded_paths),
    )


def resolve_provider(
    config: ModelConfig,
    provider_name: str | None = None,
    *,
    require_key: bool = True,
) -> ProviderConfig:
    """解析并可选校验指定供应商。"""

    requested = (provider_name or config.default_provider).strip()
    requested = PROVIDER_ALIASES.get(requested, requested)
    provider = config.providers.get(requested)
    if provider is None:
        raise ModelConfigError(
            f"未知生图供应商：{requested}。可用供应商："
            f"{', '.join(sorted(config.providers))}"
        )
    if not provider.enabled:
        raise ModelConfigError(f"生图供应商已禁用：{requested}")
    if provider.needs_endpoint_and_model and (not provider.endpoint or not provider.model):
        raise ModelConfigError(
            f"供应商 {requested} 缺少 endpoint 或 model，请在 "
            "~/.pixel-forge/config.json 或项目 .pixel-forge/config.json 中配置。"
        )
    if require_key and not provider.api_key:
        env_hint = (
            f"环境变量 {provider.api_key_env}"
            if provider.api_key_env
            else "配置项 api_key"
        )
        raise ModelConfigError(
            f"供应商 {requested} 未配置 API Key。请设置{env_hint}，"
            "或在模型配置文件的 providers 对应项写入 api_key。"
        )
    return provider


def write_default_config(
    path: str | Path | None = None,
    *,
    overwrite: bool = False,
) -> Path:
    """写入不含真实密钥的完整配置模板。"""

    destination = Path(path).expanduser() if path else default_user_config_path()
    if destination.exists() and not overwrite:
        raise ModelConfigError(
            f"配置文件已存在：{destination}。如需覆盖请使用 --force。"
        )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(DEFAULT_CONFIG, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return destination.resolve()


__all__ = [
    "CONFIG_SCHEMA_VERSION",
    "DEFAULT_CONFIG",
    "ModelConfig",
    "ModelConfigError",
    "ProviderConfig",
    "SUPPORTED_ADAPTERS",
    "default_user_config_path",
    "load_model_config",
    "project_config_path",
    "resolve_provider",
    "write_default_config",
]

