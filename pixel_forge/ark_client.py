"""火山引擎 Ark 图片生成接口客户端。"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import requests
from PIL import Image

DEFAULT_ARK_ENDPOINT = "https://ark.cn-beijing.volces.com/api/v3/images/generations"
DEFAULT_ARK_MODEL = "doubao-seedream-5-5-261028"


class ArkAPIError(RuntimeError):
    """Ark 接口调用失败时抛出的异常。"""


@dataclass(frozen=True)
class ArkGenerationResult:
    """单张参考图的生成结果。"""

    reference_file: str
    metadata_file: str
    model: str
    width: int
    height: int
    elapsed_seconds: float
    sha256: str
    usage: dict[str, Any]


def _sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _extract_error(response: requests.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return f"HTTP {response.status_code}"
    error = payload.get("error")
    if isinstance(error, dict):
        code = error.get("code") or error.get("type") or ""
        message = error.get("message") or ""
        return f"HTTP {response.status_code} {code} {message}".strip()
    message = payload.get("message") or payload.get("detail") or response.text[:300]
    return f"HTTP {response.status_code} {message}".strip()


class ArkImageClient:
    """封装 Ark 文生图请求、重试、下载与元数据保存。"""

    def __init__(
        self,
        api_key: str | None = None,
        *,
        endpoint: str = DEFAULT_ARK_ENDPOINT,
        model: str = DEFAULT_ARK_MODEL,
        timeout_seconds: int = 180,
        max_retries: int = 3,
    ) -> None:
        key = api_key if api_key is not None else os.environ.get("ARK_API_KEY", "")
        if not key.strip():
            raise ArkAPIError(
                "未找到 ARK_API_KEY。请先在当前终端设置该环境变量，不要把密钥写入代码。"
            )
        self._api_key = key.strip()
        self.endpoint = endpoint
        self.model = model
        self.timeout_seconds = timeout_seconds
        self.max_retries = max(1, max_retries)
        self._session = requests.Session()
        self._session.headers.update(
            {
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            }
        )

    def build_payload(
        self,
        prompt: str,
        *,
        size: str = "2K",
        response_format: str = "url",
        output_format: str = "png",
        background: str = "transparent",
        watermark: bool = False,
    ) -> dict[str, Any]:
        """构造 Seedream 5.5 文生图请求体。"""

        if not prompt.strip():
            raise ValueError("提示词不能为空")
        if len(prompt) > 300:
            # 官方文档建议中文提示词不超过 300 字，超长时及时失败便于精简。
            raise ValueError(f"中文提示词长度为 {len(prompt)}，超过建议上限 300 字")
        if response_format not in {"url", "b64_json"}:
            raise ValueError(f"不支持的 response_format：{response_format}")
        if output_format not in {"png", "jpeg"}:
            raise ValueError(f"不支持的 output_format：{output_format}")
        if background not in {"auto", "transparent", "opaque"}:
            raise ValueError(f"不支持的 background：{background}")
        if output_format == "jpeg" and background == "transparent":
            raise ValueError("JPEG 不支持 transparent 背景")
        return {
            "model": self.model,
            "prompt": prompt.strip(),
            "size": size,
            "response_format": response_format,
            "output_format": output_format,
            "background": background,
            "stream": False,
            "watermark": watermark,
        }

    def _post_with_retry(self, payload: dict[str, Any]) -> dict[str, Any]:
        last_error = ""
        for attempt in range(1, self.max_retries + 1):
            try:
                response = self._session.post(
                    self.endpoint,
                    json=payload,
                    timeout=self.timeout_seconds,
                )
            except requests.RequestException as exc:
                last_error = f"网络请求异常：{type(exc).__name__}"
                if attempt < self.max_retries:
                    time.sleep(min(20, 3 * (2 ** (attempt - 1))))
                    continue
                raise ArkAPIError(last_error) from exc

            if response.status_code in {408, 409, 429, 500, 502, 503, 504}:
                last_error = _extract_error(response)
                if attempt < self.max_retries:
                    retry_after = response.headers.get("Retry-After")
                    delay = float(retry_after) if retry_after and retry_after.isdigit() else 4.0 * attempt
                    time.sleep(min(30.0, delay))
                    continue
                raise ArkAPIError(f"Ark 接口暂时不可用：{last_error}")

            if not response.ok:
                raise ArkAPIError(f"Ark 接口返回错误：{_extract_error(response)}")
            try:
                data = response.json()
            except ValueError as exc:
                raise ArkAPIError("Ark 接口返回了非 JSON 响应") from exc
            if not isinstance(data, dict):
                raise ArkAPIError("Ark 接口响应结构异常")
            return data
        raise ArkAPIError(f"Ark 接口调用失败：{last_error}")

    def _download_url(self, url: str) -> bytes:
        if not url.startswith(("https://", "http://")):
            raise ArkAPIError("Ark 返回的图片地址不是合法 URL")
        try:
            # 下载地址属于对象存储域名，必须使用不带 Authorization 头的独立请求，
            # 防止把 Ark API Key 发送给图片存储服务。
            response = requests.get(url, timeout=self.timeout_seconds)
            response.raise_for_status()
        except requests.RequestException as exc:
            raise ArkAPIError(f"参考图下载失败：{type(exc).__name__}") from exc
        if len(response.content) > 50 * 1024 * 1024:
            raise ArkAPIError("参考图超过 50 MB 安全上限")
        return response.content

    def generate(
        self,
        prompt: str,
        destination: str | Path,
        *,
        size: str = "2K",
        response_format: str = "url",
        output_format: str = "png",
        background: str = "transparent",
        watermark: bool = False,
    ) -> ArkGenerationResult:
        """生成并保存一张参考图，同时写入不含密钥的元数据。"""

        destination_path = Path(destination)
        destination_path.parent.mkdir(parents=True, exist_ok=True)
        payload = self.build_payload(
            prompt,
            size=size,
            response_format=response_format,
            output_format=output_format,
            background=background,
            watermark=watermark,
        )
        started = time.monotonic()
        data = self._post_with_retry(payload)
        items = data.get("data")
        if not isinstance(items, list) or not items:
            raise ArkAPIError("Ark 响应中缺少 data[0]")
        first = items[0]
        if not isinstance(first, dict):
            raise ArkAPIError("Ark 响应 data[0] 结构异常")
        if response_format == "url":
            image_url = first.get("url")
            if not isinstance(image_url, str) or not image_url:
                raise ArkAPIError("Ark 响应中缺少图片 URL")
            image_bytes = self._download_url(image_url)
        else:
            encoded = first.get("b64_json")
            if not isinstance(encoded, str) or not encoded:
                raise ArkAPIError("Ark 响应中缺少 b64_json")
            try:
                image_bytes = base64.b64decode(encoded, validate=True)
            except ValueError as exc:
                raise ArkAPIError("Ark 返回的 b64_json 无法解码") from exc

        destination_path.write_bytes(image_bytes)
        try:
            with Image.open(destination_path) as image:
                width, height = image.size
                detected_format = image.format or output_format.upper()
                image.verify()
        except OSError as exc:
            destination_path.unlink(missing_ok=True)
            raise ArkAPIError("Ark 返回内容不是可读取的图片") from exc

        elapsed = round(time.monotonic() - started, 3)
        digest = _sha256_bytes(image_bytes)
        metadata_path = destination_path.with_suffix(".json")
        usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
        metadata = {
            "provider": "volcengine-ark",
            "endpoint": self.endpoint,
            "model": data.get("model") or self.model,
            "prompt": prompt.strip(),
            "request": {
                "size": size,
                "response_format": response_format,
                "output_format": output_format,
                "background": background,
                "stream": False,
                "watermark": watermark,
            },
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
        metadata_path.write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        return ArkGenerationResult(
            reference_file=destination_path.as_posix(),
            metadata_file=metadata_path.as_posix(),
            model=str(metadata["model"]),
            width=width,
            height=height,
            elapsed_seconds=elapsed,
            sha256=digest,
            usage=usage,
        )


__all__ = [
    "ArkAPIError",
    "ArkGenerationResult",
    "ArkImageClient",
    "DEFAULT_ARK_ENDPOINT",
    "DEFAULT_ARK_MODEL",
]

