#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Run the canonical Canvas retrieval adapter for cognitive evaluation."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any

from _workflow_common import (
    CANVAS_BASE_ADAPTER_ID,
    CANVAS_BASE_RELATIVE_PATH,
    CANVAS_BASE_VIEW,
    MIN_CANVAS_COLONS,
    canvas_name_is_linkable,
    derive_question_context,
    load_jsonish,
    sha256_file,
    validate_retrieval_signals,
    vault_root_for,
    workspace_root,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def run_json(command: list[str], cwd: Path) -> dict[str, Any]:
    completed = subprocess.run(
        command,
        cwd=cwd,
        check=False,
        text=True,
        encoding="utf-8",
        errors="replace",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if completed.returncode != 0:
        detail = completed.stderr.strip() or completed.stdout.strip() or f"exit={completed.returncode}"
        raise RuntimeError(f"Canvas retrieval failed: {detail}")
    try:
        data = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("Canvas retrieval did not return valid JSON") from exc
    if not isinstance(data, dict):
        raise RuntimeError("Canvas retrieval JSON root must be an object")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(
        description="用认知评测固定的 Python Canvas Base adapter 执行确定性 Canvas 召回"
    )
    parser.add_argument("question_file", type=Path)
    parser.add_argument("--retrieval-signals", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--verify-final", type=int, default=3)
    args = parser.parse_args()

    if args.top < 1:
        parser.error("--top 必须 >= 1")
    if args.verify_final < 0:
        parser.error("--verify-final 必须 >= 0")

    ctx = derive_question_context(args.question_file)
    signals_path = args.retrieval_signals.resolve()
    signals = load_jsonish(signals_path)
    validate_retrieval_signals(signals)

    root = workspace_root()
    vault = vault_root_for(ctx.question_file)
    base_file = (vault / CANVAS_BASE_RELATIVE_PATH).resolve()
    if not base_file.is_file():
        parser.error(f"固定 Canvas Base 不存在：{base_file}")

    ranker = (
        root
        / ".windsurf"
        / "skills"
        / "math-canvas-knowledge-indexer"
        / "scripts"
        / "rank_canvas_candidates.py"
    )
    matcher = (
        root
        / ".windsurf"
        / "skills"
        / "base-content-matcher"
        / "scripts"
        / "query_base.py"
    )
    if not ranker.is_file():
        parser.error(f"Canvas ranker 不存在：{ranker}")
    if not matcher.is_file():
        parser.error(f"Base matcher 不存在：{matcher}")

    command = [
        sys.executable,
        "-X",
        "utf8",
        str(ranker),
        "--base",
        str(base_file),
        "--view",
        CANVAS_BASE_VIEW,
        "--vault",
        str(vault),
        "--base-engine",
        "python",
        "--query",
        signals["query"],
    ]
    for expand in signals["expands"]:
        command.extend(["--expand", expand])
    command.extend(
        [
            "--min-canvas-colons",
            str(MIN_CANVAS_COLONS),
            "--top",
            str(args.top),
            "--verify-final",
            str(args.verify_final),
            "--json",
        ]
    )

    rank = run_json(command, cwd=root)
    if rank.get("base_engine") != "python":
        raise RuntimeError("ranker did not use the required Python Canvas Base adapter")
    if rank.get("min_canvas_colons") != MIN_CANVAS_COLONS:
        raise RuntimeError("ranker did not apply the required Canvas filename filter")
    if int(rank.get("base_match_count") or 0) <= 0:
        raise RuntimeError("Python Canvas Base adapter returned 0 members; stop instead of widening scope")
    results = rank.get("results")
    if not isinstance(results, list) or not results:
        raise RuntimeError("ranker returned no Canvas results")
    if any(not isinstance(item, dict) or not canvas_name_is_linkable(str(item.get("path") or "")) for item in results):
        raise RuntimeError("ranker results contain Canvas filenames with fewer than two full-width Chinese colons")

    rank["retrieval_contract"] = {
        "adapter_id": CANVAS_BASE_ADAPTER_ID,
        "min_canvas_colons": MIN_CANVAS_COLONS,
        "membership_semantics": (
            "Apply the .base filters deterministically to Canvas JSON, including "
            "metadata.frontmatter; this is the canonical membership adapter for this Canvas corpus."
        ),
        "base_file": str(base_file),
        "base_file_sha256": sha256_file(base_file),
        "base_view": CANVAS_BASE_VIEW,
        "vault": str(vault),
        "retrieval_signals_file": str(signals_path),
        "retrieval_signals_sha256": sha256_file(signals_path),
        "ranker_file": str(ranker.resolve()),
        "ranker_sha256": sha256_file(ranker.resolve()),
        "base_matcher_file": str(matcher.resolve()),
        "base_matcher_sha256": sha256_file(matcher.resolve()),
        "python_executable": str(Path(sys.executable).resolve()),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(rank, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
