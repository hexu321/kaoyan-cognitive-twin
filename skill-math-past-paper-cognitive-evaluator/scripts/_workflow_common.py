#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Shared deterministic helpers for the past-paper cognitive evaluator."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
from typing import Any


H2_RE = re.compile(r"^##\s+(.+?)\s*$", re.MULTILINE)
PREDICTION_TAGS = {
    "covered": "预测熟练",
    "uncertain": "预测不确定",
    "blocked": "预测不熟练",
}
ALL_PREDICTION_TAGS = set(PREDICTION_TAGS.values())


@dataclass(frozen=True)
class QuestionContext:
    question_file: Path
    year_dir: Path
    exam_root: Path
    manifest_path: Path
    state_path: Path
    manifest_entry: dict[str, Any]
    question_id: str
    year: int
    question_number: int
    knowledge_file: Path


def read_json(path: Path) -> dict[str, Any]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"JSON 根节点必须是对象：{path}")
    return data


def write_json_atomic(path: Path, data: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def read_text_with_newline(path: Path) -> tuple[str, str]:
    raw = path.read_bytes()
    text = raw.decode("utf-8")
    newline = "\r\n" if b"\r\n" in raw else "\n"
    return text.replace("\r\n", "\n"), newline


def write_text_atomic(path: Path, text: str, newline: str = "\n") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    normalized = text.replace("\r\n", "\n")
    payload = normalized.replace("\n", newline)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(payload.encode("utf-8"))
    tmp.replace(path)


def workspace_root() -> Path:
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".windsurf").is_dir():
            return parent
    raise RuntimeError("无法从脚本位置确定工作区根目录")


def vault_root_for(path: Path) -> Path:
    resolved = path.resolve()
    parts = list(resolved.parts)
    for i, part in enumerate(parts):
        if part == "资料库":
            return Path(*parts[: i + 1])
    fallback = workspace_root() / "资料库"
    if fallback.is_dir():
        return fallback
    raise RuntimeError("无法确定 Obsidian Vault 根目录")


def _knowledge_filename(exam_root: Path) -> str:
    m = re.search(r"(\d{4})年真题", exam_root.name)
    if not m:
        raise ValueError(f"无法从总目录名称推导考试年份：{exam_root.name}")
    return f"数学{m.group(1)}年知识点补充.md"


def derive_question_context(question_file: Path) -> QuestionContext:
    question = question_file.resolve()
    if not question.is_file():
        raise FileNotFoundError(f"题目文件不存在：{question}")

    year_dir = question.parent
    manifest_path = year_dir / "manifest.json"
    state_path = year_dir / "cognitive-evaluation.json"
    if not manifest_path.is_file():
        raise FileNotFoundError(f"缺少 manifest.json：{manifest_path}")

    if year_dir.parent.name != "年份题目":
        raise ValueError(f"题目文件不在标准 年份题目/<年份> 目录：{question}")

    exam_root = year_dir.parent.parent
    manifest = read_json(manifest_path)
    year = int(manifest.get("year") or year_dir.name)

    entry = next(
        (
            item
            for item in manifest.get("questions", [])
            if isinstance(item, dict) and item.get("question_file") == question.name
        ),
        None,
    )
    if not entry:
        raise ValueError(f"manifest 中找不到题目文件：{question.name}")

    number = int(entry["question_number"])
    question_id = f"{year}-Q{number}"
    knowledge_file = exam_root / _knowledge_filename(exam_root)

    return QuestionContext(
        question_file=question,
        year_dir=year_dir,
        exam_root=exam_root,
        manifest_path=manifest_path,
        state_path=state_path,
        manifest_entry=entry,
        question_id=question_id,
        year=year,
        question_number=number,
        knowledge_file=knowledge_file,
    )


def derive_year_dir(target: Path) -> Path:
    path = target.resolve()
    if path.is_file():
        return derive_question_context(path).year_dir
    if (path / "manifest.json").is_file():
        return path
    raise ValueError(f"既不是标准题目文件，也不是年份目录：{path}")


def question_context_from_year_and_entry(year_dir: Path, entry: dict[str, Any]) -> QuestionContext:
    return derive_question_context(year_dir / str(entry["question_file"]))


def get_question_record(
    state: dict[str, Any],
    question_id: str,
    current_evaluation_id: str | None = None,
) -> dict[str, Any]:
    record = state.get("questions", {}).get(question_id)
    if not isinstance(record, dict):
        raise KeyError(f"状态文件中不存在题目记录：{question_id}")
    if not current_evaluation_id:
        return record

    evaluations = record.get("current_evaluations", [])
    for item in evaluations:
        if isinstance(item, dict) and item.get("evaluation_id") == current_evaluation_id:
            return item
    raise KeyError(f"找不到 current evaluation：{current_evaluation_id}")


def canvas_path(item: Any) -> str:
    if isinstance(item, str):
        return item
    if isinstance(item, dict):
        value = item.get("path")
        if isinstance(value, str):
            return value
    raise ValueError(f"无法从 Canvas 项中取得 path：{item!r}")


def canvas_wikilink(item: Any) -> str:
    value = canvas_path(item)
    name = Path(value).name if value else value
    if not name:
        raise ValueError("Canvas 路径为空")
    return f"[[{name}]]"


def extract_h2_section(text: str, heading: str) -> str:
    matches = list(H2_RE.finditer(text))
    for i, match in enumerate(matches):
        if match.group(1).strip() == heading:
            start = match.end()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            return text[start:end].strip()
    return ""


def section_hashes(text: str, headings: tuple[str, ...] = ("题目", "解答", "官方解析")) -> dict[str, str]:
    result: dict[str, str] = {}
    for heading in headings:
        body = extract_h2_section(text, heading)
        result[heading] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return result


def replace_or_append_h2_section(text: str, heading: str, body: str) -> str:
    body = body.strip()
    matches = list(H2_RE.finditer(text))
    for i, match in enumerate(matches):
        if match.group(1).strip() == heading:
            start = match.start()
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            replacement = f"## {heading}\n\n{body}\n\n" if body else ""
            return (text[:start] + replacement + text[end:]).rstrip() + "\n"
    if not body:
        return text.rstrip() + "\n"
    return text.rstrip() + f"\n\n## {heading}\n\n{body}\n"


def remove_h2_section(text: str, heading: str) -> str:
    return replace_or_append_h2_section(text, heading, "")


def split_frontmatter(text: str) -> tuple[str, str]:
    if not text.startswith("---\n"):
        raise ValueError("题目 Markdown 缺少 YAML frontmatter")
    end = text.find("\n---\n", 4)
    if end < 0:
        raise ValueError("题目 Markdown frontmatter 未闭合")
    return text[4:end], text[end + 5 :]


def join_frontmatter(frontmatter: str, body: str) -> str:
    return f"---\n{frontmatter.rstrip()}\n---\n{body.lstrip()}"


def _find_key_block(lines: list[str], key: str) -> tuple[int, int] | None:
    start = next((i for i, line in enumerate(lines) if line == f"{key}:"), None)
    if start is None:
        return None
    end = start + 1
    while end < len(lines):
        line = lines[end]
        if line and not line.startswith((" ", "\t")) and re.match(r"^[^:#][^:]*:", line):
            break
        end += 1
    return start, end


def sync_frontmatter(
    frontmatter: str,
    selected_canvases: list[Any],
    rejected_canvases: list[Any],
    prediction: str,
) -> str:
    if prediction not in PREDICTION_TAGS:
        raise ValueError(f"未知 prediction：{prediction}")

    lines = frontmatter.split("\n")
    selected_links = [canvas_wikilink(item) for item in selected_canvases]
    rejected_links = {canvas_wikilink(item) for item in rejected_canvases}

    source_block = _find_key_block(lines, "题目来源")
    if source_block is None:
        lines.extend(["题目来源:"] + [f'  - "{link}"' for link in selected_links])
    else:
        start, end = source_block
        block = lines[start + 1 : end]
        cleaned: list[str] = []
        for line in block:
            if any(link in line for link in rejected_links):
                continue
            cleaned.append(line)
        for link in selected_links:
            if not any(link in line for line in cleaned):
                cleaned.append(f'  - "{link}"')
        lines[start + 1 : end] = cleaned

    tag_block = _find_key_block(lines, "tags")
    prediction_tag = PREDICTION_TAGS[prediction]
    if tag_block is None:
        lines.extend(["tags:", f"  - {prediction_tag}"])
    else:
        start, end = tag_block
        raw = lines[start + 1 : end]
        tags: list[str] = []
        for line in raw:
            m = re.match(r"^\s*-\s*(.*?)\s*$", line)
            if m:
                value = m.group(1).strip().strip('"').strip("'")
                if value not in ALL_PREDICTION_TAGS and value not in tags:
                    tags.append(value)
        tags.append(prediction_tag)
        lines[start + 1 : end] = [f"  - {tag}" for tag in tags]

    return "\n".join(lines).rstrip()


def preferred_gap_heading(text: str) -> str:
    for heading in ("知识点补充", "知识缺口"):
        if extract_h2_section(text, heading) or re.search(rf"^##\s+{re.escape(heading)}\s*$", text, re.MULTILINE):
            return heading
    return "知识缺口"


def upsert_question_gap_content(text: str, body: str) -> tuple[str, str]:
    heading = preferred_gap_heading(text)
    other = "知识缺口" if heading == "知识点补充" else "知识点补充"
    text = remove_h2_section(text, other)
    if body.strip():
        text = replace_or_append_h2_section(text, heading, body)
    else:
        text = remove_h2_section(text, heading)
    return text, heading


def question_gap_task_link(ctx: QuestionContext, heading: str, checked: bool = False) -> str:
    # Central knowledge-gap note is a review checklist, not an embed view.
    mark = "x" if checked else " "
    return f"- [{mark}] [[{ctx.question_file.stem}#{heading}]]"


def upsert_central_question_embed(
    text: str,
    ctx: QuestionContext,
    heading: str,
    has_gaps: bool,
) -> str:
    # Remove the legacy format where the central file stored full gap content under ## <question_id>.
    text = remove_h2_section(text, ctx.question_id)

    year_heading = str(ctx.year)
    matches = list(H2_RE.finditer(text))
    year_match = next(
        ((i, match) for i, match in enumerate(matches) if match.group(1).strip() == year_heading),
        None,
    )

    if year_match is None:
        if not has_gaps:
            return text.rstrip() + "\n"
        task_link = question_gap_task_link(ctx, heading, checked=False)
        return text.rstrip() + f"\n\n## {year_heading}\n{task_link}\n"

    i, match = year_match
    start = match.end()
    end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
    body = text[start:end].strip()
    lines = [line for line in body.splitlines() if line.strip()]

    # Remove any old representation for this question and preserve a user's checked state.
    question_rel = ctx.question_file.relative_to(ctx.exam_root).as_posix()
    question_name = ctx.question_file.name
    question_stem = ctx.question_file.stem

    def is_current_question_gap_link(line: str) -> bool:
        return (
            (
                question_rel in line
                or question_name in line
                or question_stem in line
            )
            and ("#知识缺口]]" in line or "#知识点补充]]" in line)
        )

    matching_indexes = [
        index for index, line in enumerate(lines) if is_current_question_gap_link(line)
    ]
    checked = any(
        re.match(r"^\s*-\s*\[[xX]\]\s+", lines[index]) is not None
        for index in matching_indexes
    )
    insert_at = matching_indexes[0] if matching_indexes else len(lines)
    lines = [line for line in lines if not is_current_question_gap_link(line)]

    if has_gaps:
        lines.insert(
            min(insert_at, len(lines)),
            question_gap_task_link(ctx, heading, checked=checked),
        )

    new_body = "\n".join(lines).strip()
    if not new_body:
        return remove_h2_section(text, year_heading)

    updated = replace_or_append_h2_section(text, year_heading, new_body)
    # Keep the central checklist compact: no blank line between year heading and tasks.
    return re.sub(
        rf"(^##\s+{re.escape(year_heading)}\s*\n)\n",
        r"\1",
        updated,
        count=1,
        flags=re.MULTILINE,
    )


def markdown_gap_body(gaps: list[dict[str, Any]]) -> str:
    chunks: list[str] = []
    for index, gap in enumerate(gaps, start=1):
        missing = str(gap.get("missing_knowledge") or "未说明").strip()
        route = str(gap.get("route_step") or "未说明").strip()
        gap_type = str(gap.get("gap_type") or "未分类").strip()
        why = str(gap.get("why_current_canvas_is_insufficient") or "未说明").strip()
        recommendation = gap.get("recommended_canvas")
        addition = str(gap.get("recommended_addition") or "未说明").strip()

        if isinstance(recommendation, str) and recommendation.strip() and recommendation.strip() != "unresolved":
            rec = recommendation.strip()
            if not rec.startswith("[["):
                rec = f"[[{Path(rec).name}]]"
        else:
            rec = "未确定（需主 Agent 再定位）"

        chunks.extend(
            [
                f"- **缺口 {index}：{missing}**",
                f"  - **卡点位置**：{route}",
                f"  - **缺口类型**：{gap_type}",
                f"  - **为什么当前 Canvas 不够**：{why}",
                f"  - **建议补到 Canvas**：{rec}",
                f"  - **建议补充**：{addition}",
            ]
        )
    return "\n".join(chunks)


MATH_FIELD_NAMES = (
    "route_step",
    "missing_knowledge",
    "why_current_canvas_is_insufficient",
    "recommended_addition",
)

NAKED_MATH_PATTERNS = (
    re.compile(r"(?<![$\w])(?:[A-Za-z][A-Za-z0-9_]*\([^\n)]*\)|[A-Za-z](?:')?)\s*(?:=|>|<|≥|≤|≠)\s*[^，。；、\n]+"),
    re.compile(r"\|[A-Za-z][^|\n]{0,40}\|"),
    re.compile(r"(?<![$\w])(?:ln|sin|cos|tan|exp)\s*(?:\(|\|)"),
    re.compile(r"(?<![$\w])[A-Za-z]\^[A-Za-z0-9{}+\-]+"),
    re.compile(r"(?<![$\w])[A-Za-z][²³]"),
)


def _strip_math_spans(text: str) -> str:
    # Remove already-correct Obsidian/LaTeX math and wikilinks before checking for naked formulas.
    text = re.sub(r"\$[^$]+\$", " ", text)
    text = re.sub(r"!?\[\[.*?\]\]", " ", text)
    return text


def find_naked_math(text: str) -> list[str]:
    stripped = _strip_math_spans(text)
    hits: list[str] = []
    for pattern in NAKED_MATH_PATTERNS:
        for match in pattern.finditer(stripped):
            value = match.group(0).strip()
            if value and value not in hits:
                hits.append(value)
    return hits


def validate_gap_payload(data: dict[str, Any]) -> list[dict[str, Any]]:
    gaps = data.get("knowledge_gaps")
    if not isinstance(gaps, list):
        raise ValueError("Full Gap Auditor JSON 缺少 knowledge_gaps[]")
    if any(not isinstance(item, dict) for item in gaps):
        raise ValueError("knowledge_gaps[] 中每一项必须为对象")
    declared = data.get("gap_count")
    if declared is not None and int(declared) != len(gaps):
        raise ValueError(f"gap_count={declared} 与 knowledge_gaps 数量 {len(gaps)} 不一致")

    for index, gap in enumerate(gaps, start=1):
        for field in MATH_FIELD_NAMES:
            value = str(gap.get(field) or "")
            hits = find_naked_math(value)
            if hits:
                raise ValueError(
                    f"knowledge_gaps[{index}].{field} 含未使用 $...$ 的数学表达式：{hits[0]}"
                )
    return gaps


def load_jsonish(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8").strip()
    fence = chr(96) * 3
    if text.startswith(fence):
        lines = text.splitlines()
        if lines and lines[0].startswith(fence):
            lines = lines[1:]
        if lines and lines[-1].strip() == fence:
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("JSON 文件根节点必须为对象")
    return data
