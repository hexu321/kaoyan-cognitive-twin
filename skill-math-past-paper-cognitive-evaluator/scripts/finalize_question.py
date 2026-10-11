#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Finalize one evaluated question: state, gap note, frontmatter, embed, and verification."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import sys
from typing import Any

from _workflow_common import (
    ALL_PREDICTION_TAGS,
    PREDICTION_TAGS,
    canvas_wikilink,
    derive_question_context,
    invalid_canvas_source_link,
    extract_h2_section,
    get_question_record,
    join_frontmatter,
    load_jsonish,
    markdown_gap_body,
    read_json,
    read_text_with_newline,
    section_hashes,
    sha256_file,
    split_frontmatter,
    sync_frontmatter,
    upsert_central_question_embed,
    upsert_question_gap_content,
    validate_agent_metadata,
    validate_gap_payload,
    vault_root_for,
    write_json_atomic,
    write_text_atomic,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def extract_tags(frontmatter: str) -> list[str]:
    lines = frontmatter.split("\n")
    start = next((i for i, line in enumerate(lines) if line == "tags:"), None)
    if start is None:
        return []
    tags: list[str] = []
    for line in lines[start + 1 :]:
        if line and not line.startswith((" ", "\t")) and re.match(r"^[^:#][^:]*:", line):
            break
        m = re.match(r"^\s*-\s*(.*?)\s*$", line)
        if m:
            tags.append(m.group(1).strip().strip('"').strip("'"))
    return tags


def restore_file(path: Path, existed: bool, data: bytes | None) -> None:
    if existed:
        assert data is not None
        path.write_bytes(data)
    elif path.exists():
        path.unlink()


def verify(
    question_text: str,
    before_hashes: dict[str, str],
    central_text: str,
    state: dict[str, Any],
    ctx,
    record: dict[str, Any],
    original_prediction: str,
    gaps: list[dict[str, Any]],
) -> list[str]:
    errors: list[str] = []

    after_hashes = section_hashes(question_text)
    if after_hashes != before_hashes:
        errors.append("题目/解答/官方解析正文发生变化")

    frontmatter, _ = split_frontmatter(question_text)
    source_match = re.search(r"(?m)^题目来源:\n((?:[ \t].*(?:\n|$))*)", frontmatter)
    if source_match and any(invalid_canvas_source_link(line) for line in source_match.group(1).splitlines()):
        errors.append("题目来源仍含不足两个中文全角冒号（：）的 Canvas 链接")
    selected = record.get("selected_canvases", [])
    rejected = record.get("rejected_canvases", [])
    for item in selected:
        link = canvas_wikilink(
            item,
            all_items=selected + rejected,
            vault_root=vault_root_for(ctx.question_file),
        )
        if link not in frontmatter:
            errors.append(f"缺少 selected Canvas：{link}")
    for item in rejected:
        link = canvas_wikilink(
            item,
            all_items=selected + rejected,
            vault_root=vault_root_for(ctx.question_file),
        )
        if link in frontmatter:
            errors.append(f"误写 rejected Canvas：{link}")

    tags = extract_tags(frontmatter)
    expected_tag = PREDICTION_TAGS.get(original_prediction)
    prediction_tags = [tag for tag in tags if tag in ALL_PREDICTION_TAGS]
    if prediction_tags != [expected_tag]:
        errors.append(f"预测标签异常：{prediction_tags}，期望 {[expected_tag]}")

    gap_heading = None
    gap_body = ""
    for heading in ("知识点补充", "知识缺口"):
        body = extract_h2_section(question_text, heading)
        if body:
            gap_heading = heading
            gap_body = body
            break

    year_body = extract_h2_section(central_text, str(ctx.year))
    question_stem = ctx.question_file.stem
    expected_ref = (
        f"[[{question_stem}#{gap_heading}]]"
        if gap_heading
        else ""
    )
    task_pattern = (
        re.compile(rf"^\s*-\s*\[[ xX]\]\s+{re.escape(expected_ref)}\s*$", re.MULTILINE)
        if expected_ref
        else None
    )
    legacy_body = extract_h2_section(central_text, ctx.question_id)

    if gaps:
        if not gap_heading:
            errors.append("题目文件缺少知识缺口正文")
        if gap_body.count("**缺口 ") != len(gaps):
            errors.append("题目文件中的知识缺口数量与 Auditor 输出不一致")
        if not year_body or task_pattern is None or task_pattern.search(year_body) is None:
            errors.append("总知识点补充文件缺少当前题 checklist 双链")
        if legacy_body:
            errors.append("总知识点补充文件仍残留旧版题号正文")
    else:
        if gap_heading:
            errors.append("gap_count=0 但题目仍保留知识缺口正文")
        if question_stem in year_body and ("#知识缺口]]" in year_body or "#知识点补充]]" in year_body):
            errors.append("gap_count=0 但总知识点补充文件仍保留当前题双链")
        if legacy_body:
            errors.append("gap_count=0 但总知识点补充文件仍保留旧版题号正文")

    refreshed = get_question_record(state, ctx.question_id, record.get("evaluation_id") if record.get("evaluation_kind") == "current" else None)
    if refreshed.get("baseline_frozen") is not True:
        errors.append("baseline 不再是 frozen")
    if refreshed.get("prediction") != original_prediction:
        errors.append("prediction 被 finalize 改写")

    return errors


def main() -> int:
    parser = argparse.ArgumentParser(description="自动完成单题知识缺口落盘、题目写回和 Phase 8 验证")
    parser.add_argument("question_file", type=Path)
    parser.add_argument("--gap-json", required=True, type=Path, help="Full Gap Auditor 输出 JSON")
    parser.add_argument("--gap-payload", type=Path, help="实际交给 Full Gap Auditor 的输入包")
    parser.add_argument("--auditor-meta", type=Path, help="原生 Luna High Full Gap Auditor 运行元数据")
    parser.add_argument(
        "--legacy-no-agent-proof",
        action="store_true",
        help="仅用于历史修复；V2 正常流程禁止使用",
    )
    parser.add_argument("--current-evaluation-id")
    args = parser.parse_args()

    if bool(args.gap_payload) != bool(args.auditor_meta):
        parser.error("--gap-payload 与 --auditor-meta 必须同时提供")
    if not args.legacy_no_agent_proof and not (args.gap_payload and args.auditor_meta):
        parser.error("V2 finalize 必须提供 --gap-payload 与 --auditor-meta")

    ctx = derive_question_context(args.question_file)
    if not ctx.state_path.is_file():
        parser.error(f"状态文件不存在：{ctx.state_path}")

    gap_json_path = args.gap_json.resolve()
    gap_data = load_jsonish(gap_json_path)
    gaps = validate_gap_payload(gap_data)

    state = read_json(ctx.state_path)
    record = get_question_record(state, ctx.question_id, args.current_evaluation_id)
    if record.get("baseline_frozen") is not True:
        parser.error("baseline 尚未冻结，拒绝 finalize")

    if args.gap_payload and args.auditor_meta:
        gap_payload_path = args.gap_payload.resolve()
        auditor_meta_path = args.auditor_meta.resolve()
        gap_payload = load_jsonish(gap_payload_path)
        if gap_payload.get("mode") != "gap-audit":
            parser.error("gap payload mode 必须为 gap-audit")
        if str(gap_payload.get("question_id") or "") != ctx.question_id:
            parser.error("gap payload question_id 与当前题不一致")
        if gap_payload.get("baseline_frozen") is not True:
            parser.error("gap payload 未证明 baseline_frozen=true")
        auditor_meta = load_jsonish(auditor_meta_path)
        validate_agent_metadata(
            auditor_meta,
            role="full_gap_auditor",
            input_sha256=sha256_file(gap_payload_path),
            output_sha256=sha256_file(gap_json_path),
        )
        provenance = record.setdefault("provenance", {})
        provenance.update(
            {
                "gap_audit_payload_file": str(gap_payload_path),
                "gap_audit_payload_sha256": sha256_file(gap_payload_path),
                "gap_audit_output_file": str(gap_json_path),
                "gap_audit_output_sha256": sha256_file(gap_json_path),
                "gap_auditor_agent_meta_file": str(auditor_meta_path),
                "gap_auditor_agent_meta_sha256": sha256_file(auditor_meta_path),
                "gap_auditor_agent_id": auditor_meta["agent_id"],
                "gap_auditor_model": auditor_meta["model"],
                "gap_auditor_reasoning_effort": auditor_meta["reasoning_effort"],
                "gap_auditor_native_subagent": True,
                "gap_auditor_devspace_agent": False,
            }
        )

    original_prediction = str(record.get("prediction", ""))
    if original_prediction not in PREDICTION_TAGS:
        parser.error(f"状态中的 prediction 无效：{original_prediction}")

    question_text, question_newline = read_text_with_newline(ctx.question_file)
    before_hashes = section_hashes(question_text)
    frontmatter, body = split_frontmatter(question_text)

    selected = record.get("selected_canvases", [])
    rejected = record.get("rejected_canvases", [])
    if not isinstance(selected, list) or not isinstance(rejected, list):
        parser.error("状态中的 selected_canvases / rejected_canvases 必须为数组")

    new_frontmatter = sync_frontmatter(
        frontmatter,
        selected,
        rejected,
        original_prediction,
        vault_root_for(ctx.question_file),
    )

    gap_body = markdown_gap_body(gaps)
    new_body, gap_heading = upsert_question_gap_content(body, gap_body)
    new_question_text = join_frontmatter(new_frontmatter, new_body)

    if ctx.knowledge_file.exists():
        central_text, central_newline = read_text_with_newline(ctx.knowledge_file)
    else:
        central_text = f"# {ctx.knowledge_file.stem}\n"
        central_newline = question_newline

    new_central_text = upsert_central_question_embed(
        central_text,
        ctx=ctx,
        heading=gap_heading,
        has_gaps=bool(gaps),
    )

    timestamp = now_iso()
    record["gap_audit_complete"] = True
    record["gap_count"] = len(gaps)
    record["knowledge_gaps"] = gaps
    record["gap_audit_completed_at"] = timestamp
    record["writeback_complete"] = False
    record["phase8_verified"] = False

    tracked = [ctx.question_file, ctx.knowledge_file, ctx.state_path]
    backups: dict[Path, tuple[bool, bytes | None]] = {
        path: (path.exists(), path.read_bytes() if path.exists() else None) for path in tracked
    }

    try:
        write_text_atomic(ctx.question_file, new_question_text, question_newline)
        write_text_atomic(ctx.knowledge_file, new_central_text, central_newline)
        write_json_atomic(ctx.state_path, state)

        check_question, _ = read_text_with_newline(ctx.question_file)
        check_central, _ = read_text_with_newline(ctx.knowledge_file)
        check_state = read_json(ctx.state_path)
        check_record = get_question_record(check_state, ctx.question_id, args.current_evaluation_id)

        errors = verify(
            check_question,
            before_hashes,
            check_central,
            check_state,
            ctx,
            check_record,
            original_prediction,
            gaps,
        )
        if errors:
            raise RuntimeError("；".join(errors))

        check_record["writeback_complete"] = True
        check_record["phase8_verified"] = True
        check_record["finalized_at"] = now_iso()

        if (
            check_record.get("evaluation_kind") == "current"
            and check_record.get("contamination_status") == "clean"
        ):
            incidents = check_state.get("process_incidents", [])
            if isinstance(incidents, list):
                for incident in incidents:
                    if not isinstance(incident, dict):
                        continue
                    if incident.get("question_id") != ctx.question_id:
                        continue
                    if incident.get("resolved_at"):
                        continue
                    if incident.get("resolution_condition") != "clean_current_finalize":
                        continue
                    incident["resolved_at"] = now_iso()
                    incident["status"] = "resolved"
                    incident["resolution"] = (
                        "由 clean current evaluation 完成 Gap Audit、finalize 与 Phase 8 后自动解决"
                    )
                    incident["resolved_by_evaluation_id"] = check_record.get("evaluation_id")

        write_json_atomic(ctx.state_path, check_state)

    except Exception:
        for path, (existed, data) in backups.items():
            restore_file(path, existed, data)
        raise

    print(f"FINALIZE_OK {ctx.question_id}")
    print(f"gap_count={len(gaps)}")
    print(f"knowledge_file={ctx.knowledge_file}")
    print(f"question_file={ctx.question_file}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
