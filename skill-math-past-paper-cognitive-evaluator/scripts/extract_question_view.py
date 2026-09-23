#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Expose only the safe question section of a standardized past-paper Markdown note."""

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


def extract_section(text: str, heading: str) -> str:
    matches = list(H2_RE.finditer(text))
    target = None
    for i, match in enumerate(matches):
        if match.group(1).strip() == heading:
            target = (i, match)
            break
    if target is None:
        raise ValueError(f"missing required section: ## {heading}")
    i, match = target
    start = match.end()
    end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
    return text[start:end].strip()


def main() -> int:
    parser = argparse.ArgumentParser(description="输出真题 Markdown 的安全题面，不暴露解答")
    parser.add_argument("question_file", type=Path)
    args = parser.parse_args()

    path = args.question_file.resolve()
    if not path.is_file():
        parser.error(f"文件不存在：{path}")

    text = path.read_text(encoding="utf-8")
    question = extract_section(text, "题目")

    forbidden = ("## 解答", "## 官方解析")
    if any(marker in question for marker in forbidden):
        raise ValueError("题目区结构异常：安全视图中检测到解答标题")

    payload = {
        "source_file": str(path),
        "file_name": path.name,
        "note_title": path.stem,
        "question_markdown": question,
        "image_embeds": EMBED_RE.findall(question),
        "safe_view": True,
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
