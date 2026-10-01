#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Validate native Luna High cognitive-agent outputs before they can enter workflow state."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from _workflow_common import (
    load_jsonish,
    sha256_file,
    validate_agent_metadata,
    validate_gap_payload,
    validate_mind_test_payload,
    validate_retrieval_signals,
    validate_selection_payload,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="严格校验认知评测子 Agent 输出")
    parser.add_argument(
        "--kind",
        required=True,
        choices=("retrieval-signals", "selection", "mind-test", "gap-audit", "agent-meta"),
    )
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--retrieval-signals", type=Path)
    parser.add_argument("--selection", type=Path)
    parser.add_argument("--role")
    parser.add_argument("--input-artifact", type=Path)
    parser.add_argument("--output-artifact", type=Path)
    parser.add_argument("--locator-continuity", action="store_true")
    parser.add_argument("--locator-turn-b-input", type=Path)
    parser.add_argument("--locator-turn-a-output", type=Path)
    parser.add_argument("--locator-turn-b-output", type=Path)
    parser.add_argument("--prebaseline", action="store_true")
    args = parser.parse_args()

    data = load_jsonish(args.input.resolve())

    if args.kind == "retrieval-signals":
        validate_retrieval_signals(data)
    elif args.kind == "selection":
        signals = (
            load_jsonish(args.retrieval_signals.resolve())
            if args.retrieval_signals
            else None
        )
        validate_selection_payload(data, signals)
    elif args.kind == "mind-test":
        if not args.selection:
            parser.error("--kind mind-test 必须提供 --selection")
        selection = load_jsonish(args.selection.resolve())
        validate_selection_payload(selection)
        validate_mind_test_payload(data, selection["selected_canvases"])
    elif args.kind == "gap-audit":
        validate_gap_payload(data)
    else:
        if not args.role or not args.input_artifact:
            parser.error("--kind agent-meta 必须提供 --role 与 --input-artifact")
        validate_agent_metadata(
            data,
            role=args.role,
            input_sha256=sha256_file(args.input_artifact.resolve()),
            output_sha256=(
                sha256_file(args.output_artifact.resolve())
                if args.output_artifact
                else None
            ),
            require_locator_continuity=args.locator_continuity,
            locator_turn_b_input_sha256=(
                sha256_file(args.locator_turn_b_input.resolve())
                if args.locator_turn_b_input
                else None
            ),
            locator_turn_a_output_sha256=(
                sha256_file(args.locator_turn_a_output.resolve())
                if args.locator_turn_a_output
                else None
            ),
            locator_turn_b_output_sha256=(
                sha256_file(args.locator_turn_b_output.resolve())
                if args.locator_turn_b_output
                else None
            ),
            prebaseline=args.prebaseline,
        )

    print(
        json.dumps(
            {
                "valid": True,
                "kind": args.kind,
                "input": str(args.input.resolve()),
            },
            ensure_ascii=False,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
