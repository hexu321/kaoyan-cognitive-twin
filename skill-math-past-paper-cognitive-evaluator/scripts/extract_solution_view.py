#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Expose solution sections only after the question baseline is frozen."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
EMBED_RE = re.compile(r"!\[\[([^\]]+)\]\]")


def extract_optional_section(text: str, heading: str) -> str:
    matches = list(H2_RE.finditer(text))
    for i, match in enumerate(matches):
        if match.group(1).strip() == heading:
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            return text[start:end].strip()
    return ""


def baseline_is_frozen(state_path: Path, question_id: str, evaluation_id: str | None = None) -> bool:
    if not state_path.is_file():
        return False
    data = json.loads(state_path.read_text(encoding="utf-8"))
    record = data.get("questions", {}).get(question_id, {})
    if evaluation_id:
        return any(
            item.get("evaluation_id") == evaluation_id and item.get("baseline_frozen") is True
            for item in record.get("current_evaluations", [])
            if isinstance(item, dict)
        )
    return record.get("baseline_frozen") is True


def main() -> int:
    parser = argparse.ArgumentParser(description="baseline 冻结后输出标准解答与官方解析")
    parser.add_argument("question_file", type=Path)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--question-id", required=True)
    parser.add_argument("--current-evaluation-id", help="验证指定 current evaluation 已冻结")
    args = parser.parse_args()

    question_path = args.question_file.resolve()
    state_path = args.state.resolve()
    if not question_path.is_file():
        parser.error(f"题目文件不存在：{question_path}")
    if not baseline_is_frozen(state_path, args.question_id, args.current_evaluation_id):
        parser.error("baseline 尚未冻结，拒绝输出任何解答内容")

    text = question_path.read_text(encoding="utf-8")
    solution = extract_optional_section(text, "解答")
    official = extract_optional_section(text, "官方解析")
    payload = {
        "source_file": str(question_path),
        "question_id": args.question_id,
        "evaluation_id": args.current_evaluation_id,
        "baseline_frozen": True,
        "solution_markdown": solution,
        "official_analysis_markdown": official,
        "image_embeds": EMBED_RE.findall(solution + "\n" + official),
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
