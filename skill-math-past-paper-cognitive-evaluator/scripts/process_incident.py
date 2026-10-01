#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Create, inspect, and resolve workflow incidents for cognitive evaluation."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

from _workflow_common import derive_question_context, read_json, write_json_atomic

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def manual_resolution_allowed(incident: dict) -> bool:
    return incident.get("resolution_condition") != "clean_current_finalize"


def main() -> int:
    parser = argparse.ArgumentParser(description="管理认知评测 process_incidents")
    parser.add_argument("question_file", type=Path)
    sub = parser.add_subparsers(dest="command", required=True)

    create = sub.add_parser("create")
    create.add_argument("--type", required=True, dest="incident_type")
    create.add_argument("--evidence", action="append", required=True)
    create.add_argument(
        "--resolution-condition",
        default="manual",
        choices=("manual", "clean_current_finalize"),
    )
    create.add_argument("--evaluation-id")

    resolve = sub.add_parser("resolve")
    resolve.add_argument("--incident-id", required=True)
    resolve.add_argument("--resolution", required=True)
    resolve.add_argument("--evaluation-id")

    sub.add_parser("list")
    args = parser.parse_args()

    ctx = derive_question_context(args.question_file)
    if not ctx.state_path.is_file():
        parser.error(f"状态文件不存在：{ctx.state_path}")
    state = read_json(ctx.state_path)
    incidents = state.setdefault("process_incidents", [])
    if not isinstance(incidents, list):
        parser.error("state.process_incidents 必须为数组")

    if args.command == "list":
        matches = [
            item for item in incidents
            if isinstance(item, dict) and item.get("question_id") == ctx.question_id
        ]
        import json
        print(json.dumps(matches, ensure_ascii=False, indent=2))
        return 0

    if args.command == "create":
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        incident_id = f"{ctx.question_id}-incident-{stamp}"
        incidents.append(
            {
                "incident_id": incident_id,
                "question_id": ctx.question_id,
                "evaluation_id": args.evaluation_id,
                "incident_type": args.incident_type,
                "status": "stopped_process_issue",
                "evidence": [item.strip() for item in args.evidence if item.strip()],
                "resolution_condition": args.resolution_condition,
                "created_at": now_iso(),
                "resolved_at": None,
            }
        )
        write_json_atomic(ctx.state_path, state)
        print(f"INCIDENT_CREATED {incident_id}")
        return 0

    incident = next(
        (
            item for item in incidents
            if isinstance(item, dict) and item.get("incident_id") == args.incident_id
        ),
        None,
    )
    if not incident:
        parser.error(f"找不到 incident：{args.incident_id}")
    if incident.get("resolved_at"):
        parser.error("incident 已解决，拒绝重复覆盖 resolution")
    if not manual_resolution_allowed(incident):
        parser.error(
            "该 incident 的 resolution_condition=clean_current_finalize；"
            "禁止手工 resolve，必须由 clean current evaluation 完成 Gap Audit、finalize 与 Phase 8 后自动解决"
        )

    incident["resolved_at"] = now_iso()
    incident["status"] = "resolved"
    incident["resolution"] = args.resolution
    if args.evaluation_id:
        incident["resolved_by_evaluation_id"] = args.evaluation_id
    write_json_atomic(ctx.state_path, state)
    print(f"INCIDENT_RESOLVED {args.incident_id}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
