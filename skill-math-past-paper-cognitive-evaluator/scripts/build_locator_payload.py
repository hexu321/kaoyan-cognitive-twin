#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Build the deterministic Turn-B payload for the same Canvas Locator agent."""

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
        raise ValueError("命令未返回 JSON 对象")
    return data


def validate_rank_contract(
    rank: dict[str, Any],
    *,
    signals_path: Path,
    vault: Path,
) -> dict[str, Any]:
    if rank.get("base_engine") != "python":
        raise ValueError("认知评测只接受 Python Canvas Base adapter 生成的 rank result")
    if rank.get("min_canvas_colons") != MIN_CANVAS_COLONS:
        raise ValueError("rank result 未使用认知评测要求的 Canvas 文件名双冒号过滤")
    if int(rank.get("base_match_count") or 0) <= 0:
        raise ValueError("Python Canvas Base adapter 没有候选；拒绝构造 Turn B payload")

    contract = rank.get("retrieval_contract")
    if not isinstance(contract, dict):
        raise ValueError("rank result 缺少 retrieval_contract；必须由 run_canvas_retrieval.py 生成")
    if contract.get("adapter_id") != CANVAS_BASE_ADAPTER_ID:
        raise ValueError("rank result adapter_id 与认知评测固定 Canvas Base adapter 不一致")
    if contract.get("min_canvas_colons") != MIN_CANVAS_COLONS:
        raise ValueError("rank result retrieval_contract 缺少双冒号过滤约束")
    if contract.get("base_view") != CANVAS_BASE_VIEW:
        raise ValueError("rank result base_view 与认知评测固定视图不一致")
    if str(contract.get("retrieval_signals_sha256") or "") != sha256_file(signals_path):
        raise ValueError("rank result retrieval_signals_sha256 与实际检索信号不一致")

    base_file = (vault / CANVAS_BASE_RELATIVE_PATH).resolve()
    if str(contract.get("base_file") or "") != str(base_file):
        raise ValueError("rank result base_file 与认知评测固定 Base 不一致")
    if not base_file.is_file():
        raise ValueError(f"固定 Canvas Base 不存在：{base_file}")
    if str(contract.get("base_file_sha256") or "") != sha256_file(base_file):
        raise ValueError("rank result base_file_sha256 与当前 Base 文件不一致")

    root = workspace_root()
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
    if not ranker.is_file() or not matcher.is_file():
        raise ValueError("当前 ranker / base matcher 文件不存在")
    if str(contract.get("ranker_sha256") or "") != sha256_file(ranker):
        raise ValueError("rank result ranker_sha256 与当前 rank_canvas_candidates.py 不一致")
    if str(contract.get("base_matcher_sha256") or "") != sha256_file(matcher):
        raise ValueError("rank result base_matcher_sha256 与当前 query_base.py 不一致")

    return contract


def main() -> int:
    parser = argparse.ArgumentParser(description="生成 Canvas Locator Turn B 的确定性候选证据包")
    parser.add_argument("question_file", type=Path)
    parser.add_argument("--safe-view", required=True, type=Path)
    parser.add_argument("--retrieval-signals", required=True, type=Path)
    parser.add_argument("--rank-result", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()

    ctx = derive_question_context(args.question_file)
    safe_path = args.safe_view.resolve()
    signals_path = args.retrieval_signals.resolve()
    rank_path = args.rank_result.resolve()

    safe_view = load_jsonish(safe_path)
    if safe_view.get("safe_view") is not True:
        parser.error("safe-view 未标记 safe_view=true")
    if str(safe_view.get("source_file") or "") != str(ctx.question_file):
        parser.error("safe-view source_file 与当前题不一致")

    signals = load_jsonish(signals_path)
    validate_retrieval_signals(signals)

    rank = load_jsonish(rank_path)

    root = workspace_root()
    reader = root / ".windsurf" / "skills" / "canvas-reader" / "scripts" / "read_canvas_original_text.py"
    vault = vault_root_for(ctx.question_file)
    try:
        retrieval_contract = validate_rank_contract(
            rank,
            signals_path=signals_path,
            vault=vault,
        )
    except ValueError as exc:
        parser.error(str(exc))

    results = rank.get("results")
    if not isinstance(results, list) or not results:
        parser.error("rank result 缺少 results[]")

    candidates: list[dict[str, Any]] = []
    contents: list[dict[str, Any]] = []
    seen: set[str] = set()
    for index, item in enumerate(results):
        if not isinstance(item, dict):
            parser.error(f"rank results[{index}] 必须为对象")
        raw_path = item.get("path")
        if not isinstance(raw_path, str) or not raw_path.strip():
            parser.error(f"rank results[{index}] 缺少 path")
        path = str(Path(raw_path).resolve())
        if not canvas_name_is_linkable(path):
            parser.error(f"Canvas 文件名少于两个中文全角冒号（：）：{path}")
        if path in seen:
            parser.error(f"rank results 存在重复 path：{path}")
        seen.add(path)
        candidate = {
            "path": path,
            "rank": item.get("rank"),
            "score": item.get("score"),
            "best_group": item.get("best_group"),
            "best_evidence": item.get("best_evidence"),
            "verification": item.get("verification"),
        }
        candidates.append(candidate)
        reader_output = run_json(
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
        contents.append(
            {
                "path": path,
                "reader_output": reader_output,
            }
        )

    payload = {
        "payload_version": 1,
        "mode": "locator-turn-b",
        "question_id": ctx.question_id,
        "safe_view_sha256": sha256_file(safe_path),
        "retrieval_signals_sha256": sha256_file(signals_path),
        "rank_result_file": str(rank_path),
        "rank_result_sha256": sha256_file(rank_path),
        "safe_question": safe_view,
        "retrieval_signals": signals,
        "rank_metadata": {
            "base_engine": rank.get("base_engine"),
            "base_adapter_id": retrieval_contract.get("adapter_id"),
            "min_canvas_colons": retrieval_contract.get("min_canvas_colons"),
            "base_file": retrieval_contract.get("base_file"),
            "base_file_sha256": retrieval_contract.get("base_file_sha256"),
            "base_view": retrieval_contract.get("base_view"),
            "base_match_count": rank.get("base_match_count"),
            "resolved_canvas_count": rank.get("resolved_canvas_count"),
            "verification_policy": rank.get("verification_policy"),
            "ranker_sha256": retrieval_contract.get("ranker_sha256"),
            "base_matcher_sha256": retrieval_contract.get("base_matcher_sha256"),
        },
        "candidate_canvases": candidates,
        "candidate_canvas_contents": contents,
        "instructions": (
            "这是同一个 Canvas Locator 的 Turn B。只根据 safe_question、retrieval_signals "
            "与 candidate_canvas_contents 对全部 candidate_canvases 做最终二分：selected / rejected。"
            "不得读取答案、官方解析或使用未出现在候选证据中的事后路线。"
        ),
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(args.output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
