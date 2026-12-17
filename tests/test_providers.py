"""多供应商配置、密钥解析与生图适配器测试。"""

from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from PIL import Image

from pixel_forge.image_client import ImageGenerationClient
from pixel_forge.cli import main as cli_main
from pixel_forge.model_config import (
    ModelConfigError,
    ProviderConfig,
    load_model_config,
    resolve_provider,
    write_default_config,
)


def _png_bytes(color: tuple[int, int, int] = (90, 120, 210)) -> bytes:
    image = Image.new("RGBA", (32, 32), (*color, 255))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def _load_config_with_file(
    base: Path,
    data: dict,
    *,
    env: dict[str, str] | None = None,
):
    project = base / "project"
    project.mkdir(parents=True, exist_ok=True)
    config_path = base / "config.json"
    config_path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    global_path = base / "missing-home-config.json"
    with (
        patch.dict(os.environ, env or {}, clear=True),
        patch(
            "pixel_forge.model_config.default_user_config_path",
            return_value=global_path,
        ),
    ):
        return load_model_config(config_path, cwd=project)


def _dummy_provider(adapter: str, **overrides) -> ProviderConfig:
    defaults = {
        "name": "test-provider",
        "type": adapter,
        "endpoint": "https://images.example/generate",
        "model": "test-image-model",
        "api_key": "unit-test-key",
        "api_key_env": "TEST_IMAGE_KEY",
        "api_key_header": "Authorization",
        "api_key_prefix": "Bearer ",
        "size_param": "size",
        "size": "1024x1024",
        "body": {},
        "extra_body": {},
        "form": {},
        "generation_config": {},
    }
    defaults.update(overrides)
    return ProviderConfig(**defaults)


class ModelConfigTests(unittest.TestCase):
    def test_config_precedence_env_resolution_and_key_redaction(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            config = _load_config_with_file(
                base,
                {
                    "default_provider": "openai",
                    "providers": {
                        "openai": {
                            "model": "custom-image-model",
                            "headers": {"X-Workspace": "${WORKSPACE_ID}"},
                        }
                    },
                },
                env={
                    "OPENAI_API_KEY": "secret-from-env",
                    "WORKSPACE_ID": "workspace-42",
                },
            )
            provider = resolve_provider(config, "openai")
            self.assertEqual(config.default_provider, "openai")
            self.assertEqual(provider.model, "custom-image-model")
            self.assertEqual(provider.api_key, "secret-from-env")
            self.assertEqual(provider.headers["X-Workspace"], "workspace-42")
            self.assertNotIn("secret-from-env", repr(provider))
            public = provider.public_summary()
            self.assertTrue(public["api_key_configured"])
            self.assertNotIn("api_key", public)

    def test_alias_and_missing_key_error_are_helpful(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            config = _load_config_with_file(Path(temp_dir), {}, env={})
            ark = resolve_provider(config, "volcengine-ark", require_key=False)
            self.assertEqual(ark.name, "ark")
            self.assertFalse(ark.key_configured)
            with self.assertRaises(ModelConfigError) as context:
                resolve_provider(config, "ark")
            self.assertIn("ARK_API_KEY", str(context.exception))
            with self.assertRaises(ModelConfigError) as unknown:
                resolve_provider(config, "not-a-provider", require_key=False)
            self.assertIn("可用供应商", str(unknown.exception))

    def test_global_project_env_and_explicit_files_merge_in_order(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            project = base / "project"
            (project / ".pixel-forge").mkdir(parents=True)
            global_path = base / "home" / ".pixel-forge" / "config.json"
            global_path.parent.mkdir(parents=True)
            env_path = base / "env-config.json"
            explicit_path = base / "explicit-config.json"
            global_path.write_text(
                json.dumps(
                    {
                        "default_provider": "openai",
                        "providers": {
                            "openai": {
                                "model": "global-model",
                                "headers": {"X-Keep": "yes", "X-Layer": "global"},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            (project / ".pixel-forge" / "config.json").write_text(
                json.dumps(
                    {
                        "providers": {
                            "openai": {
                                "model": "project-model",
                                "headers": {"X-Layer": "project"},
                                "body": {"project_flag": True},
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            env_path.write_text(
                json.dumps(
                    {
                        "providers": {
                            "openai": {
                                "model": "env-model",
                                "headers": {"X-Layer": "env"},
                            }
                        }
                    }
                ),
                encoding="utf-8",
            )
            explicit_path.write_text(
                json.dumps(
                    {
                        "default_provider": "gemini",
                        "providers": {
                            "openai": {
                                "model": "explicit-model",
                                "headers": {"X-Layer": "explicit"},
                            }
                        },
                    }
                ),
                encoding="utf-8",
            )
            with (
                patch.dict(os.environ, {"PIXEL_FORGE_CONFIG": str(env_path)}, clear=True),
                patch(
                    "pixel_forge.model_config.default_user_config_path",
                    return_value=global_path,
                ),
            ):
                config = load_model_config(explicit_path, cwd=project)
            provider = config.providers["openai"]
            self.assertEqual(config.default_provider, "gemini")
            self.assertEqual(provider.model, "explicit-model")
            self.assertEqual(provider.headers["X-Keep"], "yes")
            self.assertEqual(provider.headers["X-Layer"], "explicit")
            self.assertTrue(provider.body["project_flag"])
            self.assertEqual(
                config.source_files,
                tuple(str(path.resolve()) for path in (global_path, project / ".pixel-forge" / "config.json", env_path, explicit_path)),
            )

    def test_default_config_template_has_no_real_secret_and_guards_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "global-config.json"
            written = write_default_config(path)
            data = json.loads(written.read_text(encoding="utf-8"))
            self.assertIn("ark", data["providers"])
            self.assertIn("openai", data["providers"])
            self.assertIn("gemini", data["providers"])
            self.assertIn("stability", data["providers"])
            self.assertIn("replicate", data["providers"])
            self.assertIn("custom_openai", data["providers"])
            self.assertTrue(
                all(not provider.get("api_key") for provider in data["providers"].values())
            )
            with self.assertRaises(ModelConfigError):
                write_default_config(path)
            write_default_config(path, overwrite=True)

    def test_cli_config_init_and_show_never_print_secret(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            base = Path(temp_dir)
            template = base / "config.json"
            with contextlib.redirect_stdout(io.StringIO()):
                code = cli_main(["config", "init", "--out", str(template), "--force"])
            self.assertEqual(code, 0)
            data = json.loads(template.read_text(encoding="utf-8"))
            data["default_provider"] = "openai"
            data["providers"]["openai"]["api_key"] = "very-secret-value"
            template.write_text(json.dumps(data), encoding="utf-8")
            output = io.StringIO()
            with (
                patch(
                    "pixel_forge.model_config.default_user_config_path",
                    return_value=base / "missing-global.json",
                ),
                patch.dict(os.environ, {}, clear=True),
                contextlib.redirect_stdout(output),
            ):
                code = cli_main(["config", "show", "--config", str(template)])
            self.assertEqual(code, 0)
            text = output.getvalue()
            self.assertIn("当前供应商：openai", text)
            self.assertIn("Key 已配置", text)
            self.assertNotIn("very-secret-value", text)


class ImageAdapterTests(unittest.TestCase):
    def test_openai_compatible_adapter_builds_payload_and_metadata(self) -> None:
        provider = _dummy_provider(
            "openai_images",
            body={"background": "transparent", "response_format": "b64_json"},
        )
        client = ImageGenerationClient(provider)
        encoded = base64.b64encode(_png_bytes()).decode("ascii")
        response = Mock()
        response.json.return_value = {
            "data": [{"b64_json": encoded}],
            "usage": {"generated_images": 1},
        }
        client._request = Mock(return_value=response)
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "output.png"
            result = client.generate("test prompt", destination)
            sent = client._request.call_args.kwargs["json"]
            self.assertEqual(sent["model"], "test-image-model")
            self.assertEqual(sent["prompt"], "test prompt")
            self.assertEqual(sent["size"], "1024x1024")
            self.assertEqual(sent["background"], "transparent")
            self.assertEqual(result.provider, "test-provider")
            self.assertEqual(result.width, 32)
            metadata = json.loads(destination.with_suffix(".json").read_text(encoding="utf-8"))
            self.assertEqual(metadata["adapter"], "openai_images")
            self.assertNotIn("unit-test-key", json.dumps(metadata))
            self.assertNotIn("Authorization", json.dumps(metadata))

    def test_gemini_native_adapter_parses_inline_image(self) -> None:
        provider = _dummy_provider(
            "gemini_images",
            endpoint="https://generativelanguage.googleapis.com/v1beta/models",
            model="gemini-image-test",
            api_key_header="x-goog-api-key",
            api_key_prefix="",
            size_param="",
            generation_config={"responseModalities": ["TEXT", "IMAGE"]},
        )
        client = ImageGenerationClient(provider)
        response = Mock()
        response.json.return_value = {
            "candidates": [
                {
                    "content": {
                        "parts": [
                            {
                                "inlineData": {
                                    "mimeType": "image/png",
                                    "data": base64.b64encode(_png_bytes((20, 180, 190))).decode("ascii"),
                                }
                            }
                        ]
                    }
                }
            ],
            "usageMetadata": {"totalTokenCount": 123},
        }
        client._request = Mock(return_value=response)
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "gemini.png"
            result = client.generate("gemini prompt", destination)
            called_url = client._request.call_args.args[1]
            sent = client._request.call_args.kwargs["json"]
            self.assertTrue(called_url.endswith("/gemini-image-test:generateContent"))
            self.assertEqual(sent["contents"][0]["parts"][0]["text"], "gemini prompt")
            self.assertEqual(sent["generationConfig"]["responseModalities"], ["TEXT", "IMAGE"])
            self.assertEqual(result.adapter, "gemini_images")
            self.assertEqual(result.width, 32)

    def test_stability_adapter_supports_multipart_image_response(self) -> None:
        provider = _dummy_provider(
            "stability",
            endpoint="https://api.stability.ai/v2beta/stable-image/generate/core",
            form={"aspect_ratio": "1:1", "output_format": "png"},
            size_param="",
            size="",
        )
        client = ImageGenerationClient(provider)
        png = _png_bytes((220, 110, 70))
        response = Mock()
        response.headers = {"Content-Type": "image/png"}
        response.content = png
        client._request = Mock(return_value=response)
        with tempfile.TemporaryDirectory() as temp_dir:
            destination = Path(temp_dir) / "stability.png"
            result = client.generate("stability prompt", destination)
            sent_files = client._request.call_args.kwargs["files"]
            self.assertEqual(sent_files["prompt"], (None, "stability prompt"))
            self.assertEqual(sent_files["aspect_ratio"], (None, "1:1"))
            self.assertEqual(result.adapter, "stability")
            self.assertEqual(destination.read_bytes(), png)

    def test_replicate_adapter_parses_prediction_output_and_plain_download(self) -> None:
        provider = _dummy_provider(
            "replicate",
            endpoint="https://api.replicate.com/v1/models/test/model/predictions",
            form={"aspect_ratio": "1:1", "output_format": "png"},
            size_param="",
            size="",
        )
        client = ImageGenerationClient(provider)
        prediction_response = Mock()
        prediction_response.json.return_value = {
            "id": "pred-1",
            "status": "succeeded",
            "output": ["https://storage.example/result.png"],
            "metrics": {"predict_time": 1.2},
        }
        client._request = Mock(return_value=prediction_response)
        download_response = Mock()
        download_response.content = _png_bytes((120, 80, 220))
        download_response.raise_for_status.return_value = None
        with (
            patch("pixel_forge.image_client.requests.get", return_value=download_response) as plain_get,
            patch.object(client._session, "get") as authorized_get,
        ):
            with tempfile.TemporaryDirectory() as temp_dir:
                result = client.generate("replicate prompt", Path(temp_dir) / "rep.png")
        sent = client._request.call_args.kwargs["json"]
        self.assertEqual(sent["input"]["prompt"], "replicate prompt")
        self.assertEqual(sent["input"]["aspect_ratio"], "1:1")
        plain_get.assert_called_once()
        authorized_get.assert_not_called()
        self.assertEqual(result.adapter, "replicate")
        self.assertEqual(result.usage["prediction_id"], "pred-1")


if __name__ == "__main__":
    unittest.main()

