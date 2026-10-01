#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build deterministic, clean payloads for Mind Tester or Full Gap Auditor."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from _workflow_common import (
    canonical_json_sha256,
    canvas_path,
    derive_question_context,
    get_question_record,
    load_jsonish,
    read_json,
    validate_selection_payload,
    vault_root_for,
    workspace_root,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

def run_json(command: list[str]) -> dict[str, Any]:
    completed = subprocess.run(
        command,
        check=True,
        text=True,
        encoding="utf-8",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    data = json.loads(completed.stdout)
    if not isinstance(data, dict):
        raise ValueError(f"命令未返回 JSON 对象：{' '.join(command)}")
    return data


def resolve_question_images(question_file: Path, refs: list[str]) -> list[dict[str, Any]]:
    if not refs:
        return []
    root = workspace_root()
    locator = root / ".windsurf" / "skills" / "obsidian-markdown" / "scripts" / "locate_obsidian_image.py"
    vault = vault_root_for(question_file)
    results: list[dict[str, Any]] = []
    for ref in refs:
        item = run_json([sys.executable, str(locator), ref, "--vault", str(vault)])
        results.append(
            {
                "embed": ref,
                "found": bool(item.get("Found")),
                "absolute_path": item.get("AbsolutePath"),
            }
        )
    return results


def load_selected(
    ctx,
    selection_json: Path | None,
    current_evaluation_id: str | None,
) -> tuple[list[Any], str]:
    if selection_json:
        data = load_jsonish(selection_json.resolve())
        validate_selection_payload(data)
        selected = data["selected_canvases"]
        return selected, str(selection_json.resolve())

    if not ctx.state_path.is_file():
        raise ValueError("当前题尚无状态记录；mind-test 首次运行请提供 --selection-json")
    state = read_json(ctx.state_path)
    record = get_question_record(state, ctx.question_id, current_evaluation_id)
    selected = record.get("selected_canvases")
    if not isinstance(selected, list):
        raise ValueError("状态记录中缺少 selected_canvases[]")
    return selected, str(ctx.state_path)


def read_selected_canvases(question_file: Path, selected: list[Any]) -> list[dict[str, Any]]:
    root = workspace_root()
    reader = root / ".windsurf" / "skills" / "canvas-reader" / "scripts" / "read_canvas_original_text.py"
    vault = vault_root_for(question_file)
    outputs: list[dict[str, Any]] = []
    for item in selected:
        path = canvas_path(item)
        result = run_json(
            [
                sys.executable,
                str(reader),
                "--workspace-root",
                str(vault),
                "--canvas",
                path,
                "--full-canvas",
            ]
        )
        outputs.append(
            {
                "selection": item,
                "canvas_path": path,
                "reader_output": result,
            }
        )
    return outputs


def build_payload(args: argparse.Namespace) -> dict[str, Any]:
    ctx = derive_question_context(args.question_file)
    root = workspace_root()
    extractor = (
        root
        / ".windsurf"
        / "skills"
        / "kaoyan-cognitive-twin"
        / "skill-math-past-paper-cognitive-evaluator"
        / "scripts"
        / "extract_question_view.py"
    )
    safe_view = run_json([sys.executable, str(extractor), str(ctx.question_file)])
    if safe_view.get("safe_view") is not True:
        raise ValueError("安全题面提取失败")
    question_markdown = str(safe_view.get("question_markdown") or "")
    image_refs = list(safe_view.get("image_embeds") or [])
    question_images = resolve_question_images(ctx.question_file, image_refs)
    selected, selection_source = load_selected(ctx, args.selection_json, args.current_evaluation_id)
    selected_contents = read_selected_canvases(ctx.question_file, selected)

    common = {
        "payload_version": 1,
        "mode": args.mode,
        "question_id": ctx.question_id,
        "question_file": str(ctx.question_file),
        "safe_question": {
            "question_markdown": question_markdown,
            "image_embeds": image_refs,
            "images": question_images,
        },
        "safe_view_sha256": canonical_json_sha256(safe_view),
        "selected_canvases": selected,
        "selected_canvas_contents": selected_contents,
        "selection_source": selection_source,
    }

    if args.mode == "mind-test":
        common["instructions"] = (
            "只使用 safe_question 与 selected_canvas_contents 做独立盲测。"
            "不得读取解答、官方解析或 rejected Canvas。"
            "对每一个关键非机械步骤都必须输出 critical_steps[] 证据链："
            "step、coverage(explicit/derivable/missing)、supporting_canvas、supporting_evidence。"
            "只有 selected Canvas 中存在可审计证据时才允许 explicit/derivable；"
            "coverage=missing 时 prediction 必须为 blocked，不能判 covered。"
            "confidence 只允许 low/medium/high，且只作辅助记录，不得覆盖证据规则。"
            "同时输出 prediction、confidence、reasoning_path_summary、critical_steps、"
            "first_blocked_step、missing_rule_candidate。"
        )
        common["forbidden_fields_present"] = False
        return common

    if not ctx.state_path.is_file():
        raise ValueError("gap-audit 需要已冻结 baseline")
    state = read_json(ctx.state_path)
    record = get_question_record(state, ctx.question_id, args.current_evaluation_id)
    if record.get("baseline_frozen") is not True:
        raise ValueError("gap-audit 只能在 baseline 冻结后运行")

    # The only answer-bearing gate is extract_solution_view.py.
    solution_extractor = (
        root
        / ".windsurf"
        / "skills"
        / "kaoyan-cognitive-twin"
        / "skill-math-past-paper-cognitive-evaluator"
        / "scripts"
        / "extract_solution_view.py"
    )
    solution_command = [
        sys.executable,
        str(solution_extractor),
        str(ctx.question_file),
        "--state",
        str(ctx.state_path),
        "--question-id",
        ctx.question_id,
    ]
    if args.current_evaluation_id:
        solution_command.extend(["--current-evaluation-id", args.current_evaluation_id])
    solution_view = run_json(solution_command)
    solution = str(solution_view.get("solution_markdown") or "")
    official = str(solution_view.get("official_analysis_markdown") or "")
    official_refs = list(solution_view.get("image_embeds") or [])

    crop_paths: list[str] = []
    for raw in args.analysis_image or []:
        p = Path(raw).resolve()
        if not p.is_file():
            raise FileNotFoundError(f"解析裁切图不存在：{p}")
        crop_paths.append(str(p))

    common.update(
        {
            "baseline_prediction": record.get("prediction"),
            "baseline_frozen": True,
            "official_route": {
                "solution_markdown": solution,
                "official_analysis_markdown": official,
                "original_image_embeds": official_refs,
                "analysis_images": crop_paths,
                "note": (
                    "analysis_images 仅包含调用者显式提供的当前题安全裁切；"
                    "original_image_embeds 仅作来源记录，不应由子 Agent 自动打开整页扫描图。"
                ),
            },
            "instructions": (
                "这是 Full Gap Audit，不重新预测 baseline。沿官方路线从头到尾审计所有关键非机械步骤；"
                "发现缺口后继续检查后续步骤。必须输出纯 JSON：gap_count 与 knowledge_gaps[]。"
                "每个 gap 包含 gap_id、route_step、gap_type、missing_knowledge、"
                "why_current_canvas_is_insufficient、recommended_canvas、recommended_addition。"
                "所有数学变量、函数、等式、不等式、导数、绝对值、指数、对数等数学表达式，"
                "必须直接使用 Obsidian/LaTeX 行内公式格式 $...$；不要输出裸公式文本。"
                "例如写 $f(x)f'(x)>0$、$F(x)=f^2(x)$、$|f(1)|>|f(-1)|$，"
                "不要写 f(x)f'(x)>0、F(x)=f²(x) 或 |f(1)|>|f(-1)|。"
            ),
        }
    )
    return common


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Mind Tester / Full Gap Auditor 的确定性输入包")
    parser.add_argument("question_file", type=Path)
    parser.add_argument("--mode", required=True, choices=("mind-test", "gap-audit"))
    parser.add_argument("--selection-json", type=Path, help="首次 mind-test 时第一脑输出的 selection JSON")
    parser.add_argument("--current-evaluation-id")
    parser.add_argument(
        "--analysis-image",
        action="append",
        help="gap-audit 可重复提供当前题解析的安全裁切图片绝对路径",
    )
    parser.add_argument("--output", type=Path, help="写入 JSON 文件；省略则输出到 stdout")
    args = parser.parse_args()

    if args.mode == "gap-audit" and args.selection_json:
        parser.error("gap-audit 从已冻结状态读取 selected_canvases，不使用 --selection-json")

    payload = build_payload(args)
    rendered = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered, encoding="utf-8")
        print(args.output.resolve())
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
