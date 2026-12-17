"""支持多种主流接口形态的生图客户端。"""

from __future__ import annotations

import base64
import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from .model_config import ModelConfigError, ProviderConfig

RETRYABLE_STATUS = {408, 409, 429, 500, 502, 503, 504}
SECRET_KEYS = {"key", "api_key", "apikey", "token", "authorization"}


class ImageGenerationError(RuntimeError):
    """生图接口调用或响应解析失败。"""


@dataclass(frozen=True)
class ImageGenerationResult:
    """单张参考图的统一生成结果。"""

    reference_file: str
    metadata_file: str
    provider: str
    adapter: str
    model: str
    width: int
    height: int
    elapsed_seconds: float
    sha256: str
    usage: dict[str, Any]


def _sanitize_mapping(value: Any) -> Any:
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if str(key).lower() in SECRET_KEYS:
                result[str(key)] = "***"
            else:
                result[str(key)] = _sanitize_mapping(item)
        return result
    if isinstance(value, list):
        return [_sanitize_mapping(item) for item in value]
    return value


def _decode_data_uri(value: str) -> bytes:
    if not value.startswith("data:") or "," not in value:
        raise ImageGenerationError("图片 data URI 格式无效")
    try:
        return base64.b64decode(value.split(",", 1)[1], validate=True)
    except ValueError as exc:
        raise ImageGenerationError("图片 data URI 无法解码") from exc


class ImageGenerationClient:
    """按供应商适配器调用 OpenAI 兼容、Gemini、Stability 或 Replicate。"""

    def __init__(self, provider: ProviderConfig) -> None:
        if not provider.api_key:
            raise ModelConfigError(
                f"供应商 {provider.name} 未配置 API Key；"
                f"请设置 {provider.api_key_env or 'api_key'}。"
            )
        self.provider = provider
        self._session = requests.Session()
        self._base_headers = {
            "Accept": "application/json",
            **provider.headers,
        }
        if provider.api_key_header:
            self._base_headers[provider.api_key_header] = (
                provider.api_key_prefix + provider.api_key
            )

    def _headers(self, *, json_body: bool, accept: str | None = None) -> dict[str, str]:
        headers = dict(self._base_headers)
        if accept:
            headers["Accept"] = accept
        if json_body:
            headers["Content-Type"] = "application/json"
        return headers

    def _request(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        retry: bool = True,
        **kwargs: Any,
    ) -> requests.Response:
        attempts = self.provider.max_retries if retry else 1
        last_error = ""
        for attempt in range(1, attempts + 1):
            try:
                response = self._session.request(
                    method,
                    url,
                    headers=headers,
                    timeout=self.provider.timeout_seconds,
                    **kwargs,
                )
            except requests.RequestException as exc:
                last_error = f"网络请求异常：{type(exc).__name__}"
                if attempt < attempts:
                    time.sleep(min(20.0, 3.0 * (2 ** (attempt - 1))))
                    continue
                raise ImageGenerationError(last_error) from exc
            if response.status_code in RETRYABLE_STATUS and attempt < attempts:
                retry_after = response.headers.get("Retry-After")
                delay = (
                    float(retry_after)
                    if retry_after and retry_after.replace(".", "", 1).isdigit()
                    else 4.0 * attempt
                )
                time.sleep(min(30.0, delay))
                continue
            if not response.ok:
                raise ImageGenerationError(
                    f"{self.provider.name} 返回 HTTP {response.status_code}："
                    f"{self._response_error(response)}"
                )
            return response
        raise ImageGenerationError(f"接口调用失败：{last_error}")

    @staticmethod
    def _response_error(response: requests.Response) -> str:
        try:
            data = response.json()
        except ValueError:
            return response.text[:300] or "无错误详情"
        if isinstance(data, dict):
            error = data.get("error")
            if isinstance(error, dict):
                return str(
                    error.get("message")
                    or error.get("code")
                    or error.get("type")
                    or "接口返回错误"
                )[:500]
            return str(data.get("message") or data.get("detail") or "接口返回错误")[:500]
        return "接口返回错误"

    def _download(self, url: str) -> bytes:
        if url.startswith("data:"):
            return _decode_data_uri(url)
        if not url.startswith(("https://", "http://")):
            raise ImageGenerationError("接口返回的图片地址不是合法 URL")
        try:
            # 图片对象存储不接收 API Key，下载必须使用不带认证头的独立请求。
            response = requests.get(url, timeout=self.provider.timeout_seconds)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise ImageGenerationError(f"参考图下载失败：{type(exc).__name__}") from exc
        if len(response.content) > 50 * 1024 * 1024:
            raise ImageGenerationError("参考图超过 50 MB 安全上限")
        return response.content

    def _effective_size(self, requested: str) -> str:
        if not self.provider.size_param:
            return ""
        if self.provider.size_map:
            return self.provider.size_map.get(
                requested,
                self.provider.size or requested,
            )
        return self.provider.size or requested

    def _generate_openai_images(
        self,
        prompt: str,
        requested_size: str,
        extra_body: dict[str, Any] | None,
    ) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
        provider = self.provider
        payload: dict[str, Any] = {
            "model": provider.model,
            "prompt": prompt,
        }
        effective_size = self._effective_size(requested_size)
        if effective_size:
            payload[provider.size_param] = effective_size
        payload.update(provider.body)
        payload.update(provider.extra_body)
        if extra_body:
            payload.update(extra_body)
        payload["model"] = provider.model
        payload["prompt"] = prompt
        response = self._request(
            "POST",
            provider.endpoint,
            headers=self._headers(json_body=True),
            params=provider.query or None,
            json=payload,
        )
        data = response.json()
        if not isinstance(data, dict):
            raise ImageGenerationError("接口响应顶层不是对象")
        items = data.get("data")
        if not isinstance(items, list):
            items = data.get("images")
        if not isinstance(items, list) or not items or not isinstance(items[0], dict):
            raise ImageGenerationError("接口响应缺少 data[0]")
        first = items[0]
        encoded = first.get("b64_json") or first.get("base64")
        if isinstance(encoded, str) and encoded:
            try:
                image_bytes = base64.b64decode(encoded, validate=True)
            except ValueError as exc:
                raise ImageGenerationError("接口返回的 b64_json 无法解码") from exc
        else:
            candidate = first.get("url") or first.get("image")
            if not isinstance(candidate, str) or not candidate:
                raise ImageGenerationError("接口响应缺少图片 URL 或 Base64")
            image_bytes = self._download(candidate)
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        request_meta = {
            "payload": _sanitize_mapping(payload),
            "query": _sanitize_mapping(provider.query),
        }
        return image_bytes, request_meta, usage

    def _generate_gemini(
        self,
        prompt: str,
        _requested_size: str,
        extra_body: dict[str, Any] | None,
    ) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
        provider = self.provider
        if ":generateContent" in provider.endpoint:
            url = provider.endpoint
        else:
            url = f"{provider.endpoint.rstrip('/')}/{provider.model}:generateContent"
        generation_config = {
            **provider.generation_config,
            **provider.body,
            **provider.extra_body,
            **(extra_body or {}),
        }
        payload: dict[str, Any] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": generation_config,
        }
        response = self._request(
            "POST",
            url,
            headers=self._headers(json_body=True),
            params=provider.query or None,
            json=payload,
        )
        data = response.json()
        candidates = data.get("candidates") if isinstance(data, dict) else None
        if not isinstance(candidates, list) or not candidates:
            raise ImageGenerationError("Gemini 响应缺少 candidates")
        content = candidates[0].get("content") or {}
        parts = content.get("parts") if isinstance(content, dict) else None
        if not isinstance(parts, list):
            raise ImageGenerationError("Gemini 响应缺少图片 parts")
        image_bytes: bytes | None = None
        for part in parts:
            if not isinstance(part, dict):
                continue
            inline = part.get("inlineData") or part.get("inline_data")
            if isinstance(inline, dict) and inline.get("data"):
                try:
                    image_bytes = base64.b64decode(inline["data"], validate=True)
                except ValueError as exc:
                    raise ImageGenerationError("Gemini inlineData 无法解码") from exc
                break
            file_data = part.get("fileData") or part.get("file_data")
            if isinstance(file_data, dict) and (
                file_data.get("fileUri") or file_data.get("file_uri")
            ):
                image_bytes = self._download(
                    str(file_data.get("fileUri") or file_data.get("file_uri"))
                )
                break
        if image_bytes is None:
            raise ImageGenerationError("Gemini 响应中没有可用的图片数据")
        usage = data.get("usageMetadata") if isinstance(data.get("usageMetadata"), dict) else {}
        request_meta = {"payload": _sanitize_mapping(payload), "query": _sanitize_mapping(provider.query)}
        return image_bytes, request_meta, usage

    @staticmethod
    def _form_value(value: Any) -> str:
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        return str(value)

    def _generate_stability(
        self,
        prompt: str,
        _requested_size: str,
        extra_body: dict[str, Any] | None,
    ) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
        provider = self.provider
        form: dict[str, Any] = {
            "prompt": prompt,
            "output_format": "png",
            **provider.form,
            **provider.body,
            **provider.extra_body,
            **(extra_body or {}),
        }
        files = {
            str(key): (None, self._form_value(value))
            for key, value in form.items()
            if value is not None
        }
        response = self._request(
            "POST",
            provider.endpoint,
            headers=self._headers(json_body=False, accept="image/*"),
            params=provider.query or None,
            files=files,
        )
        content_type = response.headers.get("Content-Type", "")
        if content_type.startswith("image/") or response.content.startswith(
            (b"\x89PNG", b"\xff\xd8", b"RIFF")
        ):
            return response.content, {"form": _sanitize_mapping(form)}, {}
        try:
            data = response.json()
        except ValueError as exc:
            raise ImageGenerationError("Stability 返回内容既不是图片也不是 JSON") from exc
        encoded = data.get("image") if isinstance(data, dict) else None
        if not isinstance(encoded, str) or not encoded:
            raise ImageGenerationError("Stability 响应缺少 image")
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except ValueError as exc:
            raise ImageGenerationError("Stability image 无法解码") from exc
        usage = {
            key: value
            for key, value in data.items()
            if key in {"finish_reason", "seed"}
        }
        return image_bytes, {"form": _sanitize_mapping(form)}, usage

    def _generate_replicate(
        self,
        prompt: str,
        _requested_size: str,
        extra_body: dict[str, Any] | None,
    ) -> tuple[bytes, dict[str, Any], dict[str, Any]]:
        provider = self.provider
        input_data = {
            "prompt": prompt,
            **provider.form,
            **provider.body,
            **provider.extra_body,
            **(extra_body or {}),
        }
        payload = {"input": input_data}
        headers = self._headers(json_body=True)
        headers["Prefer"] = "wait"
        response = self._request(
            "POST",
            provider.endpoint,
            headers=headers,
            params=provider.query or None,
            json=payload,
        )
        prediction = response.json()
        if not isinstance(prediction, dict):
            raise ImageGenerationError("Replicate 响应顶层不是对象")
        started = time.monotonic()
        while prediction.get("status") in {"starting", "processing"}:
            if time.monotonic() - started > provider.poll_timeout_seconds:
                raise ImageGenerationError("Replicate 预测轮询超时")
            get_url = (prediction.get("urls") or {}).get("get")
            if not isinstance(get_url, str):
                raise ImageGenerationError("Replicate 响应缺少轮询地址")
            time.sleep(1.0)
            prediction = self._request(
                "GET",
                get_url,
                headers=self._headers(json_body=False),
                retry=False,
            ).json()
        status = prediction.get("status")
        if status != "succeeded":
            raise ImageGenerationError(
                f"Replicate 预测未成功：status={status} error={prediction.get('error')}"
            )
        output = prediction.get("output")
        candidate: str | None = None
        if isinstance(output, str):
            candidate = output
        elif isinstance(output, list) and output:
            first = output[-1]
            if isinstance(first, str):
                candidate = first
            elif isinstance(first, dict) and isinstance(first.get("url"), str):
                candidate = first["url"]
        elif isinstance(output, dict) and isinstance(output.get("url"), str):
            candidate = output["url"]
        if not candidate:
            raise ImageGenerationError("Replicate 响应中没有可用图片")
        image_bytes = self._download(candidate)
        usage = {
            "prediction_id": prediction.get("id"),
            "metrics": prediction.get("metrics") or {},
        }
        request_meta = {
            "payload": _sanitize_mapping(payload),
            "query": _sanitize_mapping(provider.query),
        }
        return image_bytes, request_meta, usage

    def generate(
        self,
        prompt: str,
        destination: str | Path,
        *,
        size: str = "1K",
        extra_body: dict[str, Any] | None = None,
    ) -> ImageGenerationResult:
        """生成并保存一张参考图，同时写入不含密钥的元数据。"""

        provider = self.provider
        if not prompt.strip():
            raise ValueError("提示词不能为空")
        if len(prompt) > provider.max_prompt_chars:
            raise ValueError(
                f"提示词长度 {len(prompt)} 超过上限 {provider.max_prompt_chars}"
            )
        destination_path = Path(destination)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        handlers = {
            "openai_images": self._generate_openai_images,
            "gemini_images": self._generate_gemini,
            "stability": self._generate_stability,
            "replicate": self._generate_replicate,
        }
        started = time.monotonic()
        image_bytes, request_meta, usage = handlers[provider.type](
            prompt.strip(),
            size,
            extra_body,
        )
        destination_path.write_bytes(image_bytes)
        try:
            with Image.open(destination_path) as image:
                width, height = image.size
                detected_format = image.format or "UNKNOWN"
                image.verify()
        except OSError as exc:
            destination_path.unlink(missing_ok=True)
            raise ImageGenerationError("接口返回内容不是可读取的图片") from exc
        elapsed = round(time.monotonic() - started, 3)
        digest = hashlib.sha256(image_bytes).hexdigest()
        metadata = {
            "provider": provider.name,
            "adapter": provider.type,
            "endpoint": provider.endpoint.split("?", 1)[0],
            "model": provider.model,
            "prompt": prompt.strip(),
            "request": request_meta,
            "image": {
                "file": destination_path.name,
                "width": width,
                "height": height,
                "format": detected_format,
                "sha256": digest,
                "bytes": len(image_bytes),
            },
            "usage": usage,
            "elapsed_seconds": elapsed,
        }
        metadata_path = destination_path.with_suffix(".json")
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return ImageGenerationResult(
            reference_file=destination_path.as_posix(),
            metadata_file=metadata_path.as_posix(),
            provider=provider.name,
            adapter=provider.type,
            model=provider.model,
            width=width,
            height=height,
            elapsed_seconds=elapsed,
            sha256=digest,
            usage=usage,
        )


__all__ = [
    "ImageGenerationClient",
    "ImageGenerationError",
    "ImageGenerationResult",
]

