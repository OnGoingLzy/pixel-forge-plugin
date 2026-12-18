"""Pixel Forge 命令行入口。"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence

from .ai_catalog import validate_ai_catalog
from .ai_pipeline import build_ai_pack, generate_references
from .ark_client import ArkAPIError
from .generator import build_pack, manifest_summary, verify_pack
from .grid_catalog import (
    GRID_SHEETS,
    effective_grid_prompt,
    grid_quality_warnings,
    recommend_grid_for_count,
    validate_grid_catalog,
)
from .grid_layout import analyze_layout, render_layout_report
from .grid_pipeline import (
    build_grid_pack,
    generate_grid_references,
)
from .grid_plan import load_grid_plan
from .image_client import ImageGenerationError
from .model_config import (
    ModelConfigError,
    load_model_config,
    resolve_provider,
    write_default_config,
)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="pixel-forge",
        description="生成可变宫格像素图参考，并处理为 16×16 至 64×64 PNG 素材库。",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    build = subparsers.add_parser("build", help="生成完整素材包与离线浏览器")
    build.add_argument(
        "--out",
        default="dist/pixel-assets",
        help="输出目录（默认：dist/pixel-assets）",
    )
    build.add_argument(
        "--force",
        action="store_true",
        help="输出目录已存在时，删除并重新生成该目录",
    )

    verify = subparsers.add_parser("verify", help="校验已生成的素材包")
    verify.add_argument(
        "pack_dir",
        nargs="?",
        default="dist/pixel-assets",
        help="待校验的素材包目录（默认：dist/pixel-assets）",
    )

    generate = subparsers.add_parser(
        "ai-generate",
        help="调用火山引擎 Seedream 生成缺失的模型参考图",
    )
    generate.add_argument(
        "--refs-dir",
        default="references/seedream",
        help="参考图与元数据保存目录（默认：references/seedream）",
    )
    generate.add_argument(
        "--workers",
        type=int,
        default=3,
        help="并发请求数，范围 1..4（默认：3）",
    )
    generate.add_argument(
        "--refresh",
        action="store_true",
        help="重新生成已存在的参考图，会产生新的接口费用",
    )
    generate.add_argument(
        "--only",
        default="",
        help="仅处理逗号分隔的参考图 ID，例如 iron_longsword,frost_prism",
    )

    process = subparsers.add_parser(
        "ai-process",
        help="把已有 Seedream 参考图处理为像素素材包（不调用接口）",
    )
    process.add_argument(
        "--refs-dir",
        default="references/seedream",
        help="参考图目录（默认：references/seedream）",
    )
    process.add_argument(
        "--out",
        default="dist/ai-pixel-assets",
        help="输出目录（默认：dist/ai-pixel-assets）",
    )
    process.add_argument(
        "--force",
        action="store_true",
        help="输出目录已存在时覆盖",
    )

    ai_build = subparsers.add_parser(
        "ai-build",
        help="生成缺失参考图并一次性产出完整 AI 像素素材包",
    )
    ai_build.add_argument(
        "--refs-dir",
        default="references/seedream",
        help="参考图与元数据保存目录（默认：references/seedream）",
    )
    ai_build.add_argument(
        "--out",
        default="dist/ai-pixel-assets",
        help="输出目录（默认：dist/ai-pixel-assets）",
    )
    ai_build.add_argument(
        "--workers",
        type=int,
        default=3,
        help="并发请求数，范围 1..4（默认：3）",
    )
    ai_build.add_argument(
        "--refresh-refs",
        action="store_true",
        help="重新生成全部参考图，会产生新的接口费用",
    )
    ai_build.add_argument(
        "--force",
        action="store_true",
        help="输出目录已存在时覆盖",
    )

    grid_generate = subparsers.add_parser(
        "grid-generate",
        help="为每张缺失的宫格计划发一次模型请求",
    )
    grid_generate.add_argument(
        "--refs-dir",
        default="references/seedream-grid",
        help="宫格参考图目录（默认：references/seedream-grid）",
    )
    grid_generate.add_argument(
        "--only",
        default="",
        help="仅处理逗号分隔的宫格 ID",
    )
    grid_generate.add_argument(
        "--plan",
        default="",
        help="项目级宫格 JSON 计划；省略时使用内置示例目录",
    )
    grid_generate.add_argument(
        "--workers",
        type=int,
        default=2,
        help="并发请求数，最多 2（默认：2）",
    )
    grid_generate.add_argument(
        "--refresh",
        action="store_true",
        help="重新生成已有宫格参考图，会产生新的接口费用",
    )
    grid_generate.add_argument(
        "--provider",
        default="",
        help="配置中的生图供应商名，例如 ark、openai、gemini、stability、replicate",
    )
    grid_generate.add_argument(
        "--config",
        default="",
        help="显式模型配置文件；默认合并 ~/.pixel-forge 与项目 .pixel-forge",
    )

    grid_process = subparsers.add_parser(
        "grid-process",
        help="把本地宫格参考图增量处理到项目级统一素材库",
    )
    grid_process.add_argument(
        "--refs-dir",
        default="references/seedream-grid",
        help="宫格参考图目录（默认：references/seedream-grid）",
    )
    grid_process.add_argument(
        "--out",
        default="dist/grid-pixel-assets",
        help="输出目录（默认：dist/grid-pixel-assets）",
    )
    grid_process.add_argument(
        "--plan",
        default="",
        help="项目级宫格 JSON 计划；省略时使用内置目录",
    )
    grid_process.add_argument(
        "--force",
        action="store_true",
        help="兼容旧命令：重建当前计划涉及的宫格，但保留库内其他素材",
    )
    grid_process.add_argument(
        "--reset",
        action="store_true",
        help="清空目标素材库后仅生成当前计划；明确需要独立/全新素材库时使用",
    )

    grid_build = subparsers.add_parser(
        "grid-build",
        help="生成缺失宫格参考图并增量更新项目级统一素材库",
    )
    grid_build.add_argument(
        "--refs-dir",
        default="references/seedream-grid",
        help="宫格参考图目录（默认：references/seedream-grid）",
    )
    grid_build.add_argument(
        "--out",
        default="dist/grid-pixel-assets",
        help="输出目录（默认：dist/grid-pixel-assets）",
    )
    grid_build.add_argument(
        "--plan",
        default="",
        help="项目级宫格 JSON 计划；省略时使用内置目录",
    )
    grid_build.add_argument(
        "--workers",
        type=int,
        default=2,
        help="并发请求数，最多 2（默认：2）",
    )
    grid_build.add_argument(
        "--refresh-refs",
        action="store_true",
        help="重新生成当前计划已有的宫格参考图，会产生新的接口费用",
    )
    grid_build.add_argument(
        "--force",
        action="store_true",
        help="兼容旧命令：重建当前计划涉及的宫格，但保留库内其他素材",
    )
    grid_build.add_argument(
        "--reset",
        action="store_true",
        help="清空目标素材库后仅生成当前计划；明确需要独立/全新素材库时使用",
    )
    grid_build.add_argument(
        "--provider",
        default="",
        help="配置中的生图供应商名；省略时使用 default_provider",
    )
    grid_build.add_argument(
        "--config",
        default="",
        help="显式模型配置文件；默认合并 ~/.pixel-forge 与项目 .pixel-forge",
    )

    status = subparsers.add_parser(
        "status",
        help="离线查看宫格计划、内容模式、提示词、参考图、调用数和输出状态",
    )
    status.add_argument(
        "--plan",
        default="",
        help="项目级宫格 JSON 计划；省略时查看内置目录",
    )
    status.add_argument(
        "--refs-dir",
        default="references/seedream-grid",
        help="宫格参考图目录（默认：references/seedream-grid）",
    )
    status.add_argument(
        "--out",
        default="dist/grid-pixel-assets",
        help="待检查素材包目录（默认：dist/grid-pixel-assets）",
    )
    status.add_argument(
        "--provider",
        default="",
        help="检查指定供应商的 Key 配置状态",
    )
    status.add_argument(
        "--config",
        default="",
        help="显式模型配置文件",
    )
    status.add_argument(
        "--show-prompts",
        action="store_true",
        help="显示每张宫格的最终生效提示词",
    )

    layout_check = subparsers.add_parser(
        "layout-check",
        help="离线检查宫格占用矩阵、错位、越界和高密度风险",
    )
    layout_check.add_argument("--plan", default="", help="项目级宫格 JSON 计划")
    layout_check.add_argument(
        "--refs-dir",
        default="references/seedream-grid",
        help="宫格参考图目录（默认：references/seedream-grid）",
    )
    layout_check.add_argument(
        "--json",
        action="store_true",
        help="输出机器可读 JSON",
    )

    recommend_grid = subparsers.add_parser(
        "recommend-grid",
        help="按素材数量推荐宫格、参考图尺寸与 6×6 风险提示",
    )
    recommend_grid.add_argument(
        "--count",
        type=int,
        required=True,
        help="需要生成的素材数量",
    )
    recommend_grid.add_argument(
        "--json",
        action="store_true",
        help="输出机器可读 JSON",
    )

    config_parser = subparsers.add_parser(
        "config",
        help="查看或初始化多供应商生图模型配置",
    )
    config_sub = config_parser.add_subparsers(dest="config_command", required=True)
    config_show = config_sub.add_parser("show", help="脱敏显示供应商、模型和 API Key 配置状态")
    config_show.add_argument("--config", default="", help="显式模型配置文件")
    config_show.add_argument("--provider", default="", help="重点显示指定供应商")
    config_init = config_sub.add_parser("init", help="写入不含真实密钥的完整配置模板")
    config_init.add_argument(
        "--out",
        default="",
        help="配置文件路径；省略时写入用户目录 ~/.pixel-forge/config.json",
    )
    config_init.add_argument(
        "--force",
        action="store_true",
        help="配置文件存在时覆盖",
    )
    return parser


def _parse_only(value: str) -> set[str] | None:
    items = {item.strip() for item in value.split(",") if item.strip()}
    return items or None


def _progress(message: str) -> None:
    print(f"[AI] {message}", flush=True)


def main(argv: Sequence[str] | None = None) -> int:
    # Windows 控制台默认编码可能不是 UTF-8，显式统一中文输出。
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command == "build":
        output = Path(args.out)
        try:
            manifest = build_pack(output, force=args.force)
        except (FileExistsError, OSError, ValueError) as exc:
            print(f"生成失败：{exc}", file=sys.stderr)
            return 1
        print(f"已生成：{manifest_summary(manifest)}")
        print(f"输出目录：{output.resolve()}")
        print(f"总览图：{(output / 'contact-sheet.png').resolve()}")
        print(f"离线浏览器：{(output / 'catalog.html').resolve()}")
        return 0

    if args.command == "verify":
        result = verify_pack(args.pack_dir)
        if result.ok:
            print(
                f"校验通过：{result.asset_count} 件素材，"
                f"共检查 {result.checked_files} 个文件。"
            )
            return 0
        print(
            f"校验失败：发现 {len(result.errors)} 个问题。",
            file=sys.stderr,
        )
        for error in result.errors:
            print(f"- {error}", file=sys.stderr)
        return 1

    if args.command == "ai-generate":
        try:
            validate_ai_catalog()
            artifacts = generate_references(
                args.refs_dir,
                only=_parse_only(args.only),
                workers=args.workers,
                refresh=args.refresh,
                progress=_progress,
            )
        except (ArkAPIError, OSError, ValueError) as exc:
            print(f"参考图生成失败：{exc}", file=sys.stderr)
            return 1
        generated = sum(1 for item in artifacts if item.generated)
        reused = len(artifacts) - generated
        print(f"参考图就绪：新生成 {generated} 张，复用 {reused} 张。")
        print(f"保存目录：{Path(args.refs_dir).resolve()}")
        return 0

    if args.command in {"ai-process", "ai-build"}:
        try:
            validate_ai_catalog()
            if args.command == "ai-build":
                generate_references(
                    args.refs_dir,
                    workers=args.workers,
                    refresh=args.refresh_refs,
                    progress=_progress,
                )
            manifest = build_ai_pack(
                args.refs_dir,
                args.out,
                force=args.force,
            )
        except (ArkAPIError, FileExistsError, FileNotFoundError, OSError, ValueError) as exc:
            print(f"AI 素材包生成失败：{exc}", file=sys.stderr)
            return 1
        output = Path(args.out)
        print(
            f"已生成：{manifest_summary(manifest)}，"
            f"模型参考图 {manifest['totals']['references']} 张。"
        )
        print(f"输出目录：{output.resolve()}")
        print(f"模型参考图总览：{(output / 'references' / 'contact-sheet.png').resolve()}")
        print(f"成品总览图：{(output / 'contact-sheet.png').resolve()}")
        print(f"离线浏览器：{(output / 'catalog.html').resolve()}")
        return 0

    if args.command == "grid-generate":
        try:
            sheets = None
            if args.plan:
                sheets = load_grid_plan(args.plan)
            else:
                validate_grid_catalog()
            artifacts = generate_grid_references(
                args.refs_dir,
                sheets=sheets,
                provider_name=args.provider or None,
                config_path=args.config or None,
                only=_parse_only(args.only),
                workers=args.workers,
                refresh=args.refresh,
                progress=_progress,
            )
        except (
            ArkAPIError,
            ImageGenerationError,
            ModelConfigError,
            OSError,
            ValueError,
        ) as exc:
            print(f"宫格参考图生成失败：{exc}", file=sys.stderr)
            return 1
        generated = sum(1 for item in artifacts if item.generated)
        reused = len(artifacts) - generated
        print(f"宫格参考图就绪：新生成 {generated} 张，复用 {reused} 张。")
        print(f"保存目录：{Path(args.refs_dir).resolve()}")
        return 0

    if args.command in {"grid-process", "grid-build"}:
        try:
            sheets = None
            if args.plan:
                sheets = load_grid_plan(args.plan)
            else:
                validate_grid_catalog()
            if args.command == "grid-build":
                generate_grid_references(
                    args.refs_dir,
                    sheets=sheets,
                    provider_name=args.provider or None,
                    config_path=args.config or None,
                    workers=args.workers,
                    refresh=args.refresh_refs,
                    progress=_progress,
                )
            manifest = build_grid_pack(
                args.refs_dir,
                args.out,
                sheets=sheets,
                force=args.force,
                reset=args.reset,
            )
        except (
            ArkAPIError,
            ImageGenerationError,
            ModelConfigError,
            FileExistsError,
            FileNotFoundError,
            OSError,
            ValueError,
        ) as exc:
            print(f"宫格素材库生成失败：{exc}", file=sys.stderr)
            return 1
        output = Path(args.out)
        print(
            f"已生成：{manifest_summary(manifest)}，"
            f"宫格参考图 {manifest['totals']['references']} 张。"
        )
        print(f"输出目录：{output.resolve()}")
        print(
            "素材库模式："
            + (
                "已按 --reset 仅保留当前计划"
                if args.reset
                else "统一素材库（本次计划已增量更新，其他宫格素材保留）"
            )
        )
        print(f"宫格参考总览：{(output / 'references' / 'contact-sheet.png').resolve()}")
        print(f"成品总览图：{(output / 'contact-sheet.png').resolve()}")
        print(f"离线浏览器：{(output / 'catalog.html').resolve()}")
        return 0

    if args.command == "status":
        try:
            sheets = load_grid_plan(args.plan) if args.plan else GRID_SHEETS
            if not args.plan:
                validate_grid_catalog()
        except (OSError, ValueError) as exc:
            print(f"无法读取宫格计划：{exc}", file=sys.stderr)
            return 1
        refs_root = Path(args.refs_dir)
        missing: list[str] = []
        print(
            f"宫格计划：{len(sheets)} 张，共 {sum(len(sheet.items) for sheet in sheets)} 个素材条目。"
        )
        for sheet in sheets:
            image_path = refs_root / f"{sheet.id}.png"
            metadata_path = image_path.with_suffix(".json")
            ready = image_path.is_file() and metadata_path.is_file()
            state = "已有" if ready else "缺失"
            logical = sheet.logical_size_value
            scale_text = (
                f"{logical}→{sheet.final_size}"
                if logical != sheet.final_size
                else str(sheet.final_size)
            )
            print(
                f"- [{state}] {sheet.id}：{sheet.name}｜{sheet.layout_label}｜"
                f"{sheet.mode_label}｜{scale_text}px｜{sheet.style_label}｜"
                f"{len(sheet.items)}/{sheet.cell_count} 格｜参考图 {sheet.reference_size}"
            )
            if not ready:
                missing.append(sheet.id)
            for warning in grid_quality_warnings(sheet):
                print(f"  提示：{warning}")
            if args.show_prompts:
                print(f"  生效提示词：{effective_grid_prompt(sheet)}")
        print(f"预计新增生图调用：{len(missing)} 张。")
        try:
            model_config = load_model_config(args.config or None)
            active_provider = resolve_provider(
                model_config,
                args.provider or None,
                require_key=False,
            )
            print(
                f"当前生图供应商：{active_provider.name} / {active_provider.type} / "
                f"{active_provider.model}，API Key "
                f"{'已配置' if active_provider.key_configured else '未配置'}。"
            )
            print(
                f"模型配置文件：{model_config.source_files[0]}"
                if len(model_config.source_files) == 1
                else "模型配置文件："
                + ("；".join(model_config.source_files) if model_config.source_files else "使用内置默认值")
            )
        except ModelConfigError as exc:
            print(f"模型配置提示：{exc}")
        output = Path(args.out)
        if (output / "manifest.json").is_file():
            result = verify_pack(output)
            if result.ok:
                manifest = json.loads(
                    (output / "manifest.json").read_text(encoding="utf-8")
                )
                references = manifest.get("totals", {}).get("references")
                print(
                    f"统一素材库校验通过：{result.asset_count} 件素材"
                    + (
                        f"，{references} 张宫格参考图。"
                        if isinstance(references, int)
                        else "。"
                    )
                )
            else:
                print(f"输出目录校验失败：{len(result.errors)} 个问题。")
        else:
            print("输出目录尚未生成。")
        return 0

    if args.command == "recommend-grid":
        try:
            recommendation = recommend_grid_for_count(args.count)
        except ValueError as exc:
            print(f"无法推荐宫格：{exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(recommendation, ensure_ascii=False, indent=2))
        else:
            print(
                f"{args.count} 个素材建议使用 {recommendation['sheet_count']} 张参考图。"
            )
            for index, sheet in enumerate(recommendation["sheets"], start=1):
                print(
                    f"- 第 {index} 张：{sheet['columns']}×{sheet['rows']}，"
                    f"放置 {sheet['item_count']} 个素材，"
                    f"建议参考图 {sheet['recommended_reference_size']}"
                )
            for warning in recommendation["warnings"]:
                print(f"提示：{warning}")
        return 0

    if args.command == "layout-check":
        try:
            sheets = load_grid_plan(args.plan) if args.plan else GRID_SHEETS
            if not args.plan:
                validate_grid_catalog()
            reports = analyze_layout(sheets, args.refs_dir)
        except (OSError, ValueError) as exc:
            print(f"布局检查失败：{exc}", file=sys.stderr)
            return 1
        if args.json:
            print(
                json.dumps(
                    [report.as_dict() for report in reports],
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            print("\n\n".join(render_layout_report(report) for report in reports))
        return 0 if all(report.status == "ok" for report in reports) else 1

    if args.command == "config":
        if args.config_command == "init":
            try:
                destination = write_default_config(
                    args.out or None,
                    overwrite=args.force,
                )
            except (ModelConfigError, OSError) as exc:
                print(f"配置模板写入失败：{exc}", file=sys.stderr)
                return 1
            print(f"已写入模型配置模板：{destination}")
            print(
                "配置模板不包含真实密钥。请在操作系统中设置 api_key_env 指向的环境变量，"
                "例如 ARK_API_KEY、OPENAI_API_KEY 或 GEMINI_API_KEY。"
            )
            return 0
        if args.config_command == "show":
            try:
                model_config = load_model_config(args.config or None)
                active_provider = resolve_provider(
                    model_config,
                    args.provider or None,
                    require_key=False,
                )
            except ModelConfigError as exc:
                print(f"模型配置读取失败：{exc}", file=sys.stderr)
                return 1
            print(f"默认供应商：{model_config.default_provider}")
            print(f"当前供应商：{active_provider.name}")
            print(
                "已加载配置："
                + ("；".join(model_config.source_files) if model_config.source_files else "无（使用内置默认值）")
            )
            for name, provider in sorted(model_config.providers.items()):
                key_state = (
                    f"Key 已配置（{provider.api_key_env or 'api_key'}）"
                    if provider.key_configured
                    else f"Key 未配置（请设置 {provider.api_key_env or 'api_key'}）"
                )
                print(
                    f"- {name}: {provider.type} | {provider.model or '<待配置>'} | "
                    f"{key_state} | {'启用' if provider.enabled else '禁用'}"
                )
            return 0

    parser.error(f"未知命令：{args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

