#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Freeze the first blind cognitive-evaluation baseline for one question."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


ALLOWED = {"covered", "uncertain", "blocked"}


def load_json(path: Path) -> dict:
    if not path.exists():
        return {"schema_version": 1, "questions": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("state root must be a JSON object")
    data.setdefault("schema_version", 1)
    data.setdefault("questions", {})
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="冻结一道真题的首次 blind baseline")
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--record", required=True, type=Path, help="待冻结 baseline JSON 记录")
    parser.add_argument("--current", action="store_true", help="追加一条 current evaluation，不覆盖首次 baseline")
    args = parser.parse_args()

    record = json.loads(args.record.read_text(encoding="utf-8"))
    question_id = str(record.get("question_id", "")).strip()
    prediction = str(record.get("prediction", "")).strip()
    if not question_id:
        parser.error("record 缺少 question_id")
    if prediction not in ALLOWED:
        parser.error("prediction 必须为 covered / uncertain / blocked")
    selected = record.get("selected_canvases")
    if not isinstance(selected, list):
        parser.error("record 的 selected_canvases 必须为数组")

    state_path = args.state.resolve()
    state = load_json(state_path)
    existing = state["questions"].get(question_id)
    if not args.current and isinstance(existing, dict) and existing.get("baseline_frozen") is True:
        parser.error(f"{question_id} 的 baseline 已冻结，拒绝覆盖")

    frozen = dict(record)
    frozen["baseline_frozen"] = True
    frozen["baseline_frozen_at"] = datetime.now(timezone.utc).isoformat()
    if args.current:
        if not isinstance(existing, dict):
            parser.error(f"{question_id} 尚无首次 baseline，不能追加 current evaluation")
        evaluations = existing.setdefault("current_evaluations", [])
        if not isinstance(evaluations, list):
            parser.error(f"{question_id}.current_evaluations 必须为数组")
        frozen["evaluation_kind"] = "current"
        frozen.setdefault("evaluation_id", f"{question_id}-current-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')}")
        if any(item.get("evaluation_id") == frozen["evaluation_id"] for item in evaluations if isinstance(item, dict)):
            parser.error(f"current evaluation id 已存在：{frozen['evaluation_id']}")
        evaluations.append(frozen)
    else:
        state["questions"][question_id] = frozen

    state_path.parent.mkdir(parents=True, exist_ok=True)
    temp = state_path.with_suffix(state_path.suffix + ".tmp")
    temp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(state_path)
    print(f"{'current evaluation' if args.current else 'baseline'} frozen: {question_id}")
    if args.current:
        print(frozen["evaluation_id"])
    print(state_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
