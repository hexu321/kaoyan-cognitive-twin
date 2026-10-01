#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Freeze a baseline/current evaluation only from validated workflow artifacts."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys
from typing import Any

from _workflow_common import (
    canvas_path,
    derive_question_context,
    load_jsonish,
    read_json,
    sha256_file,
    validate_agent_metadata,
    validate_mind_test_payload,
    validate_selection_payload,
    write_json_atomic,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def list_paths(items: list[Any]) -> list[str]:
    return [canvas_path(item) for item in items]


def contamination_from_file(path: Path | None) -> tuple[str, list[str], str | None]:
    if path is None:
        return "clean", [], None
    data = load_jsonish(path.resolve())
    severity = str(data.get("severity") or "").strip().lower()
    if severity not in {"suspected", "contaminated"}:
        raise ValueError("contamination evidence severity 必须为 suspected / contaminated")
    evidence = data.get("evidence")
    if not isinstance(evidence, list) or any(
        not isinstance(item, str) or not item.strip() for item in evidence
    ):
        raise ValueError("contamination evidence.evidence 必须是非空字符串数组")
    return severity, [item.strip() for item in evidence], str(path.resolve())


def ensure_mind_payload(
    payload: dict[str, Any],
    *,
    question_id: str,
    selected_canvases: list[Any],
) -> None:
    if payload.get("mode") != "mind-test":
        raise ValueError("mind-test-payload mode 必须为 mind-test")
    if str(payload.get("question_id") or "") != question_id:
        raise ValueError("mind-test-payload question_id 与当前题不一致")
    if payload.get("forbidden_fields_present") is not False:
        raise ValueError("mind-test-payload 未证明 forbidden_fields_present=false")
    payload_selected = payload.get("selected_canvases")
    if not isinstance(payload_selected, list):
        raise ValueError("mind-test-payload 缺少 selected_canvases[]")
    if list_paths(payload_selected) != list_paths(selected_canvases):
        raise ValueError("mind-test-payload selected_canvases 与冻结 selection 不一致")


def append_incident(
    state: dict[str, Any],
    *,
    question_id: str,
    evaluation_id: str | None,
    contamination_status: str,
    evidence: list[str],
) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    incident_id = f"{question_id}-incident-{stamp}"
    incidents = state.setdefault("process_incidents", [])
    if not isinstance(incidents, list):
        raise ValueError("state.process_incidents 必须为数组")
    incidents.append(
        {
            "incident_id": incident_id,
            "question_id": question_id,
            "evaluation_id": evaluation_id,
            "incident_type": "baseline_contamination",
            "contamination_status": contamination_status,
            "status": "stopped_process_issue",
            "evidence": evidence,
            "resolution_condition": "clean_current_finalize",
            "created_at": now_iso(),
            "resolved_at": None,
        }
    )
    return incident_id


def main() -> int:
    parser = argparse.ArgumentParser(description="从 selection + Mind Tester 输出自动组装并冻结 baseline")
    parser.add_argument("question_file", type=Path)
    parser.add_argument("--selection-json", required=True, type=Path)
    parser.add_argument("--mind-test-output", required=True, type=Path)
    parser.add_argument("--mind-test-payload", required=True, type=Path)
    parser.add_argument("--mind-tester-meta", required=True, type=Path)
    parser.add_argument("--contamination-evidence", type=Path)
    args = parser.parse_args()

    ctx = derive_question_context(args.question_file)
    if not ctx.state_path.is_file():
        parser.error("状态文件不存在；必须先运行 save_selection.py")

    state = read_json(ctx.state_path)
    state.setdefault("process_incidents", [])
    original = state.get("questions", {}).get(ctx.question_id)
    if not isinstance(original, dict):
        parser.error("状态中不存在当前题记录；必须先运行 save_selection.py")
    pending = original.get("pending_evaluation")
    if not isinstance(pending, dict):
        parser.error("当前题不存在 pending_evaluation；拒绝手工拼 baseline")

    selection_path = args.selection_json.resolve()
    mind_output_path = args.mind_test_output.resolve()
    mind_payload_path = args.mind_test_payload.resolve()
    mind_meta_path = args.mind_tester_meta.resolve()

    pending_provenance = pending.get("provenance")
    if not isinstance(pending_provenance, dict):
        parser.error("pending_evaluation 缺少 provenance")
    safe_view_file = Path(str(pending_provenance.get("safe_view_file") or "")).resolve()
    locator_turn_b_file = Path(
        str(pending_provenance.get("locator_turn_b_payload_file") or "")
    ).resolve()
    locator_meta_file = Path(
        str(pending_provenance.get("locator_agent_meta_file") or "")
    ).resolve()
    if (
        not safe_view_file.is_file()
        or not locator_turn_b_file.is_file()
        or not locator_meta_file.is_file()
    ):
        parser.error("pending provenance 指向的 safe-view / Turn B payload / locator-meta 文件不存在")
    if sha256_file(safe_view_file) != pending_provenance.get("safe_view_sha256"):
        parser.error("safe-view 文件哈希与 selection checkpoint 不一致")
    if sha256_file(locator_turn_b_file) != pending_provenance.get("locator_turn_b_payload_sha256"):
        parser.error("Locator Turn B payload 哈希与 selection checkpoint 不一致")
    if sha256_file(locator_meta_file) != pending_provenance.get("locator_agent_meta_sha256"):
        parser.error("locator-meta 文件哈希与 selection checkpoint 不一致")
    locator_meta = load_jsonish(locator_meta_file)
    validate_agent_metadata(
        locator_meta,
        role="canvas_locator",
        input_sha256=sha256_file(safe_view_file),
        require_locator_continuity=True,
        locator_turn_b_input_sha256=sha256_file(locator_turn_b_file),
        prebaseline=True,
    )

    selection = load_jsonish(selection_path)
    validate_selection_payload(selection)
    expected_selection_hash = str(
        pending.get("provenance", {}).get("selection_sha256") or ""
    )
    if sha256_file(selection_path) != expected_selection_hash:
        parser.error("selection 文件与 save_selection.py checkpoint 不一致")

    if list_paths(selection["selected_canvases"]) != list_paths(pending["selected_canvases"]):
        parser.error("selection selected_canvases 与 pending checkpoint 不一致")
    if list_paths(selection["rejected_canvases"]) != list_paths(pending["rejected_canvases"]):
        parser.error("selection rejected_canvases 与 pending checkpoint 不一致")

    mind_payload = load_jsonish(mind_payload_path)
    ensure_mind_payload(
        mind_payload,
        question_id=ctx.question_id,
        selected_canvases=pending["selected_canvases"],
    )
    mind_output = load_jsonish(mind_output_path)
    validate_mind_test_payload(mind_output, pending["selected_canvases"])

    mind_meta = load_jsonish(mind_meta_path)
    validate_agent_metadata(
        mind_meta,
        role="mind_tester",
        input_sha256=sha256_file(mind_payload_path),
        output_sha256=sha256_file(mind_output_path),
        prebaseline=True,
    )

    contamination_status, contamination_evidence, contamination_file = contamination_from_file(
        args.contamination_evidence
    )

    timestamp = now_iso()
    provenance = dict(pending.get("provenance") or {})
    provenance.update(
        {
            "mind_test_payload_file": str(mind_payload_path),
            "mind_test_payload_sha256": sha256_file(mind_payload_path),
            "mind_test_output_file": str(mind_output_path),
            "mind_test_output_sha256": sha256_file(mind_output_path),
            "mind_tester_agent_meta_file": str(mind_meta_path),
            "mind_tester_agent_meta_sha256": sha256_file(mind_meta_path),
            "mind_tester_agent_id": mind_meta["agent_id"],
            "mind_tester_model": mind_meta["model"],
            "mind_tester_reasoning_effort": mind_meta["reasoning_effort"],
            "mind_tester_native_subagent": True,
            "mind_tester_devspace_agent": False,
        }
    )
    if contamination_file:
        provenance["contamination_evidence_file"] = contamination_file
        provenance["contamination_evidence_sha256"] = sha256_file(Path(contamination_file))

    frozen = {
        "question_id": ctx.question_id,
        "evaluation_kind": pending.get("evaluation_kind", "baseline"),
        "evaluation_id": pending.get("evaluation_id"),
        "candidate_canvases": pending["candidate_canvases"],
        "selected_canvases": pending["selected_canvases"],
        "rejected_canvases": pending["rejected_canvases"],
        "prediction": mind_output["prediction"],
        "confidence": str(mind_output["confidence"]).lower(),
        "reasoning_path_summary": mind_output["reasoning_path_summary"],
        "critical_steps": mind_output["critical_steps"],
        "first_blocked_step": mind_output.get("first_blocked_step"),
        "missing_rule_candidate": mind_output.get("missing_rule_candidate"),
        "baseline_frozen": True,
        "baseline_frozen_at": timestamp,
        "contamination_status": contamination_status,
        "contamination_evidence": contamination_evidence,
        "gap_audit_complete": False,
        "writeback_complete": False,
        "phase8_verified": False,
        "provenance": provenance,
    }

    kind = frozen["evaluation_kind"]
    evaluation_id = frozen.get("evaluation_id")
    incident_id = None
    if contamination_status != "clean":
        incident_id = append_incident(
            state,
            question_id=ctx.question_id,
            evaluation_id=evaluation_id,
            contamination_status=contamination_status,
            evidence=contamination_evidence,
        )
        frozen["process_incident_id"] = incident_id

    if kind == "current":
        if original.get("baseline_frozen") is not True:
            parser.error("current evaluation 需要已有首次 baseline")
        original.pop("pending_evaluation", None)
        evaluations = original.setdefault("current_evaluations", [])
        if not isinstance(evaluations, list):
            parser.error("current_evaluations 必须为数组")
        if any(
            isinstance(item, dict) and item.get("evaluation_id") == evaluation_id
            for item in evaluations
        ):
            parser.error(f"current evaluation_id 已存在：{evaluation_id}")
        evaluations.append(frozen)
    else:
        if original.get("baseline_frozen") is True:
            parser.error("首次 baseline 已冻结，不能覆盖")
        state["questions"][ctx.question_id] = frozen

    write_json_atomic(ctx.state_path, state)
    print(f"BASELINE_FROZEN {ctx.question_id}")
    print(f"evaluation_kind={kind}")
    if evaluation_id:
        print(f"evaluation_id={evaluation_id}")
    print(f"contamination_status={contamination_status}")
    if incident_id:
        print(f"process_incident_id={incident_id}")
    print(ctx.state_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
