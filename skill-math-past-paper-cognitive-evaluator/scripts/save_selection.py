#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Persist a validated Locator selection checkpoint without freezing a baseline."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

from _workflow_common import (
    canvas_path,
    derive_question_context,
    load_jsonish,
    read_json,
    sha256_file,
    validate_agent_metadata,
    validate_retrieval_signals,
    validate_selection_payload,
    write_json_atomic,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_current_id(question_id: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    return f"{question_id}-current-{stamp}"


def main() -> int:
    parser = argparse.ArgumentParser(description="保存已校验的 Locator selection checkpoint")
    parser.add_argument("question_file", type=Path)
    parser.add_argument("--safe-view", required=True, type=Path)
    parser.add_argument("--retrieval-signals", required=True, type=Path)
    parser.add_argument("--selection-json", required=True, type=Path)
    parser.add_argument("--locator-turn-b-payload", required=True, type=Path)
    parser.add_argument("--locator-meta", required=True, type=Path)
    parser.add_argument("--current", action="store_true", help="为已有 baseline 创建新的 current 重测")
    parser.add_argument("--evaluation-id", help="可选：显式指定 current evaluation_id")
    args = parser.parse_args()

    ctx = derive_question_context(args.question_file)
    safe_view_path = args.safe_view.resolve()
    signals_path = args.retrieval_signals.resolve()
    selection_path = args.selection_json.resolve()
    turn_b_path = args.locator_turn_b_payload.resolve()
    meta_path = args.locator_meta.resolve()

    safe_view = load_jsonish(safe_view_path)
    if safe_view.get("safe_view") is not True:
        parser.error("safe-view 文件未标记 safe_view=true")
    if str(safe_view.get("source_file") or "") != str(ctx.question_file):
        parser.error("safe-view source_file 与当前题不一致")
    signals = load_jsonish(signals_path)
    selection = load_jsonish(selection_path)
    turn_b_payload = load_jsonish(turn_b_path)
    locator_meta = load_jsonish(meta_path)

    validate_retrieval_signals(signals)
    validate_selection_payload(selection, signals)
    if turn_b_payload.get("mode") != "locator-turn-b":
        parser.error("locator Turn B payload mode 必须为 locator-turn-b")
    if str(turn_b_payload.get("question_id") or "") != ctx.question_id:
        parser.error("locator Turn B payload question_id 与当前题不一致")
    if str(turn_b_payload.get("safe_view_sha256") or "") != sha256_file(safe_view_path):
        parser.error("locator Turn B payload 的 safe-view hash 与实际文件不一致")
    if str(turn_b_payload.get("retrieval_signals_sha256") or "") != sha256_file(signals_path):
        parser.error("locator Turn B payload 的 retrieval-signals hash 与实际文件不一致")
    turn_b_candidates = turn_b_payload.get("candidate_canvases")
    if not isinstance(turn_b_candidates, list):
        parser.error("locator Turn B payload 缺少 candidate_canvases[]")
    turn_b_paths = [canvas_path(item) for item in turn_b_candidates]
    selection_candidate_paths = [
        canvas_path(item) for item in selection["candidate_canvases"]
    ]
    if (
        len(turn_b_paths) != len(selection_candidate_paths)
        or set(turn_b_paths) != set(selection_candidate_paths)
    ):
        parser.error("selection candidate_canvases 与实际 Turn B payload 候选集合不一致")
    validate_agent_metadata(
        locator_meta,
        role="canvas_locator",
        input_sha256=sha256_file(safe_view_path),
        require_locator_continuity=True,
        locator_turn_b_input_sha256=sha256_file(turn_b_path),
        locator_turn_a_output_sha256=sha256_file(signals_path),
        locator_turn_b_output_sha256=sha256_file(selection_path),
        prebaseline=True,
    )

    state = (
        read_json(ctx.state_path)
        if ctx.state_path.is_file()
        else {"schema_version": 2, "questions": {}, "process_incidents": []}
    )
    state.setdefault("schema_version", 2)
    state.setdefault("questions", {})
    state.setdefault("process_incidents", [])
    existing = state["questions"].get(ctx.question_id)

    if args.current:
        if not isinstance(existing, dict) or existing.get("baseline_frozen") is not True:
            parser.error("只有已有冻结 baseline 的题目才能开始 current 重测")
        evaluation_id = args.evaluation_id or new_current_id(ctx.question_id)
        known_ids = {
            item.get("evaluation_id")
            for item in existing.get("current_evaluations", [])
            if isinstance(item, dict)
        }
        pending = existing.get("pending_evaluation")
        if isinstance(pending, dict):
            known_ids.add(pending.get("evaluation_id"))
        if evaluation_id in known_ids:
            parser.error(f"evaluation_id 已存在：{evaluation_id}")
        evaluation_kind = "current"
    else:
        if isinstance(existing, dict) and existing.get("baseline_frozen") is True:
            parser.error("首次 baseline 已冻结；重测必须使用 --current")
        evaluation_id = None
        evaluation_kind = "baseline"

    rank_metadata = turn_b_payload.get("rank_metadata")
    if not isinstance(rank_metadata, dict):
        parser.error("locator Turn B payload 缺少 rank_metadata")

    pending = {
        "evaluation_kind": evaluation_kind,
        "evaluation_id": evaluation_id,
        "question_id": ctx.question_id,
        "stage": "selection_ready",
        "selected_canvases": selection["selected_canvases"],
        "rejected_canvases": selection["rejected_canvases"],
        "candidate_canvases": selection["candidate_canvases"],
        "selection_checkpoint_at": now_iso(),
        "provenance": {
            "safe_view_file": str(safe_view_path),
            "safe_view_sha256": sha256_file(safe_view_path),
            "retrieval_signals_file": str(signals_path),
            "retrieval_signals_sha256": sha256_file(signals_path),
            "base_adapter_id": rank_metadata.get("base_adapter_id"),
            "base_file": rank_metadata.get("base_file"),
            "base_file_sha256": rank_metadata.get("base_file_sha256"),
            "base_view": rank_metadata.get("base_view"),
            "base_match_count": rank_metadata.get("base_match_count"),
            "rank_result_file": turn_b_payload.get("rank_result_file"),
            "rank_result_sha256": turn_b_payload.get("rank_result_sha256"),
            "ranker_sha256": rank_metadata.get("ranker_sha256"),
            "base_matcher_sha256": rank_metadata.get("base_matcher_sha256"),
            "selection_file": str(selection_path),
            "selection_sha256": sha256_file(selection_path),
            "locator_turn_b_payload_file": str(turn_b_path),
            "locator_turn_b_payload_sha256": sha256_file(turn_b_path),
            "locator_agent_meta_file": str(meta_path),
            "locator_agent_meta_sha256": sha256_file(meta_path),
            "locator_agent_id": locator_meta["agent_id"],
            "locator_model": locator_meta["model"],
            "locator_reasoning_effort": locator_meta["reasoning_effort"],
            "locator_native_subagent": True,
            "locator_devspace_agent": False,
            "locator_same_agent_two_turns": True,
        },
    }

    if args.current:
        assert isinstance(existing, dict)
        if isinstance(existing.get("pending_evaluation"), dict):
            parser.error("当前题已存在 pending_evaluation；先完成或显式处理该 pending")
        existing["pending_evaluation"] = pending
    else:
        if isinstance(existing, dict) and isinstance(existing.get("pending_evaluation"), dict):
            parser.error("当前题已存在 pending_evaluation")
        state["questions"][ctx.question_id] = {"pending_evaluation": pending}

    write_json_atomic(ctx.state_path, state)
    print(f"SELECTION_SAVED {ctx.question_id}")
    print(f"evaluation_kind={evaluation_kind}")
    if evaluation_id:
        print(f"evaluation_id={evaluation_id}")
    print(ctx.state_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
