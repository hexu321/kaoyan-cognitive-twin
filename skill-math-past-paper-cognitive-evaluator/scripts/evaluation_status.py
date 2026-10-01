#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Report deterministic workflow status and optionally generate the yearly evaluation report."""

from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from typing import Any

from _workflow_common import (
    canvas_path,
    derive_question_context,
    derive_year_dir,
    read_json,
    write_text_atomic,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def question_stage(record: dict[str, Any] | None) -> tuple[str, str]:
    if not isinstance(record, dict):
        return "not_started", "locator_and_selection"

    if record.get("baseline_frozen") is not True:
        if record.get("prediction") and isinstance(record.get("selected_canvases"), list):
            return "prediction_ready", "freeze_baseline"
        if isinstance(record.get("selected_canvases"), list):
            return "selection_ready", "build_mind_test_payload"
        return "not_started", "locator_and_selection"

    if record.get("gap_audit_complete") is not True:
        return "baseline_frozen", "build_gap_audit_payload"

    if record.get("writeback_complete") is not True or record.get("phase8_verified") is not True:
        return "gap_audit_complete", "finalize_question"

    return "complete", "next_question"


def active_record(record: dict[str, Any] | None) -> dict[str, Any] | None:
    if not isinstance(record, dict):
        return None
    evaluations = record.get("current_evaluations", [])
    if isinstance(evaluations, list):
        for item in reversed(evaluations):
            if isinstance(item, dict) and item.get("baseline_frozen") is True:
                return item
    return record


def selected_names(record: dict[str, Any] | None) -> list[str]:
    if not isinstance(record, dict):
        return []
    items = record.get("selected_canvases", [])
    if not isinstance(items, list):
        return []
    result: list[str] = []
    for item in items:
        try:
            result.append(Path(canvas_path(item)).name)
        except Exception:
            continue
    return result


def question_status(year: int, entry: dict[str, Any], state: dict[str, Any]) -> dict[str, Any]:
    qid = f"{year}-Q{int(entry['question_number'])}"
    original = state.get("questions", {}).get(qid)
    pending = (
        original.get("pending_evaluation")
        if isinstance(original, dict)
        else None
    )
    record = pending if isinstance(pending, dict) else active_record(
        original if isinstance(original, dict) else None
    )
    stage, next_action = question_stage(record)
    return {
        "question_id": qid,
        "question_number": int(entry["question_number"]),
        "question_file": entry["question_file"],
        "evaluation_kind": record.get("evaluation_kind", "baseline") if record else None,
        "evaluation_id": record.get("evaluation_id") if record else None,
        "stage": stage,
        "next_action": next_action,
        "baseline_frozen": bool(record and record.get("baseline_frozen") is True),
        "prediction": record.get("prediction") if isinstance(record, dict) else None,
        "selected_canvases": selected_names(record if isinstance(record, dict) else None),
        "gap_audit_complete": bool(isinstance(record, dict) and record.get("gap_audit_complete") is True),
        "gap_count": record.get("gap_count") if isinstance(record, dict) else None,
        "writeback_complete": bool(isinstance(record, dict) and record.get("writeback_complete") is True),
        "phase8_verified": bool(isinstance(record, dict) and record.get("phase8_verified") is True),
    }


def resolve_target_question(target: Path, manifest: dict[str, Any]) -> str | None:
    if not target.is_file():
        return None
    name = target.name
    for entry in manifest.get("questions", []):
        if isinstance(entry, dict) and entry.get("question_file") == name:
            return f"{int(manifest['year'])}-Q{int(entry['question_number'])}"
    raise ValueError(f"manifest 中找不到题目：{name}")


def build_status(target: Path) -> dict[str, Any]:
    year_dir = derive_year_dir(target)
    manifest = read_json(year_dir / "manifest.json")
    state_path = year_dir / "cognitive-evaluation.json"
    state = read_json(state_path) if state_path.is_file() else {"schema_version": 1, "questions": {}}
    year = int(manifest["year"])

    statuses = [
        question_status(year, entry, state)
        for entry in manifest.get("questions", [])
        if isinstance(entry, dict)
    ]

    requested_qid = resolve_target_question(target.resolve(), manifest)
    if requested_qid:
        current = next(item for item in statuses if item["question_id"] == requested_qid)
        if current["stage"] == "complete":
            idx = statuses.index(current)
            next_question = statuses[idx + 1] if idx + 1 < len(statuses) else None
        else:
            next_question = current
    else:
        next_question = next((item for item in statuses if item["stage"] != "complete"), None)
        current = next_question

    incidents = state.get("process_incidents", [])
    unresolved_incidents = [
        incident
        for incident in incidents
        if isinstance(incident, dict)
        and incident.get("status") == "stopped_process_issue"
        and not incident.get("resolved_at")
    ] if isinstance(incidents, list) else []
    completed = sum(item["stage"] == "complete" for item in statuses)
    questions_complete = completed == len(statuses) and bool(statuses)

    unresolved_ids = {
        incident.get("question_id")
        for incident in unresolved_incidents
    }
    blocker = next((item for item in statuses if item["question_id"] in unresolved_ids), None)
    if blocker:
        blocker["stage"] = "stopped_process_issue"
        blocker["next_action"] = "stop_process_issue"
        current = next_question = blocker

    workflow_blocked = bool(unresolved_incidents)
    payload = {
        "year": year,
        "year_dir": str(year_dir),
        "state_file": str(state_path),
        "total_questions": len(statuses),
        "completed_questions": completed,
        "questions_complete": questions_complete,
        "year_complete": questions_complete and not workflow_blocked,
        "current": current,
        "next_question": next_question,
        "next_action": (
            "stop_process_issue"
            if workflow_blocked
            else (
                "generate_year_report"
                if questions_complete
                else (next_question["next_action"] if next_question else "no_questions")
            )
        ),
        "questions": statuses,
        "process_incident_count": len(state.get("process_incidents", []))
        if isinstance(state.get("process_incidents", []), list)
        else 0,
        "unresolved_process_incidents": unresolved_incidents,
    }
    return payload


def render_report(year_dir: Path) -> Path:
    status = build_status(year_dir)
    if status.get("next_action") == "stop_process_issue":
        unresolved = status.get("unresolved_process_incidents", [])
        ids = [
            str(item.get("incident_id") or "?")
            for item in unresolved
            if isinstance(item, dict)
        ]
        raise RuntimeError(
            "存在 unresolved process incident，禁止生成年度报告："
            + ", ".join(ids)
        )

    manifest = read_json(year_dir / "manifest.json")
    state_path = year_dir / "cognitive-evaluation.json"
    state = read_json(state_path) if state_path.is_file() else {"questions": {}}
    year = int(manifest["year"])

    entries = [item for item in manifest.get("questions", []) if isinstance(item, dict)]
    rows: list[dict[str, Any]] = []
    prediction_counter: Counter[str] = Counter()
    contamination_counter: Counter[str] = Counter()

    for entry in entries:
        qid = f"{year}-Q{int(entry['question_number'])}"
        original = state.get("questions", {}).get(qid)
        record = active_record(original if isinstance(original, dict) else None)
        if not isinstance(record, dict):
            rows.append(
                {
                    "qid": qid,
                    "prediction": "未评测",
                    "contamination": "-",
                    "selected": [],
                    "first_block": "",
                    "gap_count": "",
                    "gaps": [],
                    "complete": False,
                }
            )
            continue

        prediction = str(record.get("prediction") or "未评测")
        contamination = str(record.get("contamination_status") or "未记录")
        prediction_counter[prediction] += 1
        contamination_counter[contamination] += 1
        gaps = record.get("knowledge_gaps", [])
        if not isinstance(gaps, list):
            gaps = []

        rows.append(
            {
                "qid": qid,
                "prediction": prediction,
                "contamination": contamination,
                "selected": selected_names(record),
                "first_block": str(record.get("first_blocked_step") or ""),
                "gap_count": len(gaps) if record.get("gap_audit_complete") is True else "未审计",
                "gaps": gaps,
                "complete": record.get("phase8_verified") is True,
            }
        )

    lines = [
        f"# {year}年认知预测报告",
        "",
        "## 汇总",
        "",
        f"- 题目总数：{len(entries)}",
        f"- 已完成闭环：{sum(1 for row in rows if row['complete'])}",
        f"- covered：{prediction_counter.get('covered', 0)}",
        f"- uncertain：{prediction_counter.get('uncertain', 0)}",
        f"- blocked：{prediction_counter.get('blocked', 0)}",
        f"- clean：{contamination_counter.get('clean', 0)}",
        f"- suspected：{contamination_counter.get('suspected', 0)}",
        f"- contaminated：{contamination_counter.get('contaminated', 0)}",
        "",
        "## 逐题",
        "",
    ]

    for row in rows:
        lines.extend(
            [
                f"### {row['qid']}",
                "",
                f"- **预测**：{row['prediction']}",
                f"- **污染状态**：{row['contamination']}",
                f"- **selected Canvas**：{', '.join(row['selected']) if row['selected'] else '无/未记录'}",
                f"- **首次卡点**：{row['first_block'] or '无/未记录'}",
                f"- **知识缺口数**：{row['gap_count']}",
            ]
        )
        if row["gaps"]:
            lines.append("- **完整知识缺口**：")
            for gap in row["gaps"]:
                missing = str(gap.get("missing_knowledge") or "未说明")
                gap_type = str(gap.get("gap_type") or "未分类")
                lines.append(f"  - [{gap_type}] {missing}")
        lines.append("")

    report_path = year_dir / f"{year}年认知预测报告.md"
    write_text_atomic(report_path, "\n".join(lines).rstrip() + "\n")
    return report_path


def main() -> int:
    parser = argparse.ArgumentParser(description="查看第二阶段恢复点，或从状态文件生成年度报告")
    parser.add_argument("target", type=Path, help="年份目录或该年份中的单题 Markdown")
    parser.add_argument("--report", action="store_true", help="生成/刷新年度认知预测报告")
    args = parser.parse_args()

    target = args.target.resolve()
    if args.report:
        year_dir = derive_year_dir(target)
        report = render_report(year_dir)
        print(report)
        return 0

    payload = build_status(target)
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
