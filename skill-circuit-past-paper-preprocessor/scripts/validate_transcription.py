#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read-only structural checks for the circuit past-paper transcription workflow.

Passing this script does not replace visual verification of circuits, formulae,
question/solution pairing, or the correctness of the official solution.
"""

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path


def find_workspace_root() -> Path:
    env = os.environ.get("FLIX_WINDOWS_ROOT") or os.environ.get("WORKSPACE_ROOT")
    if env:
        return Path(env)
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / ".windsurf" / "skills").is_dir():
            return parent
    return Path.cwd()


WORKSPACE_ROOT = find_workspace_root()
SOURCE_ROOT = WORKSPACE_ROOT / "资料库" / "A4专题研究" / "考研电路：结构" / "27年资料" / "电路考研真题" / "真题pdf"
OUTPUT_ROOT = WORKSPACE_ROOT / "资料库" / "A4专题研究" / "考研电路：结构" / "27年资料" / "电路考研真题" / "真题转录"
SOURCE_LINK_PREFIX = (
    "A4专题研究/考研电路：结构/27年资料/电路考研真题/真题pdf/"
)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require(condition, message, errors):
    if not condition:
        errors.append(message)


def source_files(year, source_root, errors):
    result = {
        "problem": source_root / f"{year}年真题.pdf",
        "solution": source_root / f"{year}年解析.pdf",
    }
    for label, path in result.items():
        require(path.is_file(), f"缺失 {label} PDF: {path}", errors)
    return result


def check_source_manifest(manifest, year, sources, errors):
    require(manifest.get("year") == year, "manifest.year 与输入年份不符", errors)
    require(manifest.get("status") in ("pending", "in_progress", "blocked", "complete"),
            "年度 status 无效", errors)
    for role, key, page_key in (
        ("problem", "problem_pdf", "problem_page_count"),
        ("solution", "solution_pdf", "solution_page_count"),
    ):
        actual = sources[role]
        recorded = manifest.get(key)
        require(isinstance(recorded, str) and Path(recorded).resolve() == actual.resolve(),
                f"{key} 不等于对应源 PDF 的绝对路径", errors)
        require(type(manifest.get(page_key)) is int and manifest[page_key] > 0,
                f"{page_key} 必须是正整数", errors)
        stored_hashes = manifest.get("source_sha256")
        expected_digest = stored_hashes.get(role) if isinstance(stored_hashes, dict) else None
        require(isinstance(expected_digest, str) and bool(re.fullmatch(r"[0-9a-f]{64}", expected_digest)),
                f"source_sha256.{role} 缺失或无效", errors)
        if actual.is_file() and isinstance(expected_digest, str):
            require(expected_digest == sha256_file(actual),
                    f"{role} PDF 与初始化记录 SHA-256 不一致，禁止继续", errors)


def extract_tags(frontmatter):
    lines = frontmatter.splitlines()
    tags = []
    for idx, line in enumerate(lines):
        if line.strip() != "tags:":
            continue
        for entry in lines[idx + 1:]:
            if not re.match(r"^\s+-\s+", entry):
                break
            tags.append(entry.strip().removeprefix("-").strip().strip("'\""))
        break
    return tags


def extract_pages(section, prefix, year, errors):
    embeds = re.findall(r"!\[\[([^\]|]+\.png)\]\]", section)
    pages = []
    for image in embeds:
        match = re.fullmatch(rf"assets/{prefix}_{year}_Page_([1-9]\d*)\.png", image)
        if match is None:
            errors.append(f"图片名不符合 {prefix} 规则: {image}")
        else:
            pages.append(int(match.group(1)))
    require(bool(embeds), f"{prefix} 图片引用缺失", errors)
    require(pages == sorted(set(pages)), f"{prefix} 图片页码非递增或重复", errors)
    return embeds, pages


def validate_note(year, number, year_dir, errors, manifest_entry=None):
    filename = f"【电路真题】{year}第{number}题.md"
    filepath = year_dir / filename
    if not filepath.is_file():
        errors.append(f"题目文件缺失: {filepath}")
        return

    content = filepath.read_text(encoding="utf-8-sig")
    match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", content, re.S)
    if not match:
        errors.append(f"{filename}: 缺少有效 YAML frontmatter")
        return

    fm = match.group(1)
    require(bool(re.search(r"(?m)^题目类型:\s*电路\s*$", fm)),
            f"{filename}: 题目类型应为电路", errors)
    require(extract_tags(fm) == [f"{year}真题", "电路"],
            f"{filename}: tags 必须且只能为 {year}真题、电路", errors)
    for attr in ("难度", "考察方向", "解题时间", "stata_count",
                 "err_count", "review_count", "last_review", "next_review"):
        require(bool(re.search(rf"(?m)^{attr}:\s*$", fm)),
                f"{filename}: {attr} 必须留空", errors)
    require(bool(re.search(r"(?m)^mistake_type::\s*$", fm)),
            f"{filename}: mistake_type:: 必须留空", errors)
    require(bool(re.search(r"(?m)^date_creation:\s*\d{4}-\d{2}-\d{2}\s*$", fm)),
            f"{filename}: date_creation 应为日期", errors)

    order = ["## 题目", "### 题干", "## 解答", "## 官方解析", "## 备注"]
    indices = [content.find("\n" + label + "\n") for label in order]
    require(all(i >= 0 for i in indices) and indices == sorted(indices),
            f"{filename}: 标题缺失或顺序错误", errors)
    if any(i < 0 for i in indices) or indices != sorted(indices):
        return

    question_section = content[indices[0]:indices[1]]
    transcribed_section = content[indices[1]:indices[2]]
    answer_section = content[indices[2]:indices[3]]
    official_section = content[indices[3]:indices[4]]
    placeholder = r"\[(?:根据原卷逐字|按本题官方解析|后续步骤|直到完整结论|最终结果|仅记录跨页)"
    require(len(transcribed_section.strip()) >= 35 and not re.search(placeholder, transcribed_section),
            f"{filename}: 题干可能未完成或含模板占位符", errors)
    require(len(answer_section.strip()) >= 45 and not re.search(placeholder, answer_section),
            f"{filename}: 解答可能未完成或含模板占位符", errors)
    require(bool(re.search(r"(?m)^\s*1[.)、]\s+", answer_section)),
            f"{filename}: 解答缺少按步骤排列的有序列表", errors)
    require(not re.search(r"(?m)^##\s*(关联专题|知识点分类|Canvas|学习建议)", content),
            f"{filename}: 第一阶段不得写入分类或 Canvas 章节", errors)

    image_paths = []
    for kind, segment in (("Prob", question_section), ("Sol", official_section)):
        paths, pages = extract_pages(segment, kind, year, errors)
        image_paths.extend(paths)
        source_name = f"{year}年{'真题' if kind == 'Prob' else '解析'}.pdf"
        require(SOURCE_LINK_PREFIX + source_name in fm,
                f"{filename}: 缺少 vault 相对路径 PDF 来源：{source_name}", errors)
        refs = [int(p) for p in re.findall(rf"{year}年{'真题' if kind == 'Prob' else '解析'}"
                                            r"\.pdf#page=([1-9]\d*)", fm)]
        require(pages == refs,
                f"{filename}: {kind} 的图片页码与 frontmatter 来源页码不一致", errors)

    for relative in image_paths:
        absolute = year_dir / relative
        require(absolute.is_file(), f"{filename}: 图片不存在：{relative}", errors)
        if absolute.is_file():
            require(absolute.stat().st_size > 0,
                    f"{filename}: 空图片：{relative}", errors)

    if manifest_entry is not None:
        require(manifest_entry.get("question_file") == filename,
                f"{filename}: manifest.question_file 不一致", errors)
        require(manifest_entry.get("question_number") == number,
                f"{filename}: manifest.question_number 不一致", errors)
        require(manifest_entry.get("problem_pages") == [
                    int(n) for n in re.findall(rf"assets/Prob_{year}_Page_(\d+)\.png",
                                               question_section)],
                f"{filename}: manifest.problem_pages 不一致", errors)
        require(manifest_entry.get("solution_pages") == [
                    int(n) for n in re.findall(rf"assets/Sol_{year}_Page_(\d+)\.png",
                                               official_section)],
                f"{filename}: manifest.solution_pages 不一致", errors)


def validate_year(manifest, year, year_dir, errors, require_complete):
    questions = manifest.get("questions")
    require(isinstance(questions, list), "manifest.questions 必须是数组", errors)
    if not isinstance(questions, list):
        return
    count = manifest.get("official_question_count")
    require(type(count) is int and count > 0,
            "整年验收前必须填写 official_question_count（真实官方总题数）", errors)
    require(type(count) is int and len(questions) == count,
            "manifest 题目条数与官方题数不符", errors)
    seen = set()
    for idx, entry in enumerate(questions, 1):
        if not isinstance(entry, dict):
            errors.append(f"第{idx}条 manifest 不是对象")
            continue
        number = entry.get("question_number")
        require(number == idx, f"manifest 顺序错误：应为题{idx}，实际为{number}", errors)
        require(entry.get("status") == "verified", f"第{idx}题未 verified", errors)
        require(bool(entry.get("verified_at")), f"第{idx}题缺少 verified_at", errors)
        if type(number) is int and number > 0 and number not in seen:
            seen.add(number)
            validate_note(year, number, year_dir, errors, entry)

    require(manifest.get("last_completed_question") == count,
            "last_completed_question 与整年题目数不一致", errors)
    if require_complete:
        require(manifest.get("status") == "complete", "年状态尚未 complete", errors)
    if manifest.get("status") == "complete" or require_complete:
        report = year_dir / "处理报告.md"
        require(report.is_file() and report.stat().st_size > 0 if report.is_file() else False,
                "整年报告不存在或为空", errors)


def main():
    parser = argparse.ArgumentParser(description="电路真题转录只读机械校验（不能替代原图核验）")
    parser.add_argument("--year", type=int, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--question", type=int)
    action.add_argument("--check-year", action="store_true")
    action.add_argument("--check-sources", action="store_true")
    parser.add_argument("--require-complete", action="store_true")
    parser.add_argument("--source-root", type=Path, default=SOURCE_ROOT)
    parser.add_argument("--output-root", type=Path, default=OUTPUT_ROOT)
    args = parser.parse_args()
    if not 1000 <= args.year <= 9999 or args.question is not None and args.question < 1:
        parser.error("年份必须是四位正整数，题号必须 >= 1")
    if args.require_complete and not args.check_year:
        parser.error("--require-complete 只能与 --check-year 同时使用")

    errors = []
    sources = source_files(args.year, args.source_root, errors)
    if not args.check_sources:
        year_dir = args.output_root / str(args.year)
        manifest_file = year_dir / "manifest.json"
        if not manifest_file.is_file():
            errors.append(f"年度 manifest 缺失: {manifest_file}")
        else:
            try:
                manifest = json.loads(manifest_file.read_text(encoding="utf-8-sig"))
            except (ValueError, OSError) as exc:
                errors.append(f"manifest 读取失败: {exc}")
            else:
                if not isinstance(manifest, dict):
                    print("FAIL: manifest 顶层必须是 JSON 对象")
                    return 1
                check_source_manifest(manifest, args.year, sources, errors)
                if args.check_year:
                    validate_year(manifest, args.year, year_dir, errors, args.require_complete)
                else:
                    validate_note(args.year, args.question, year_dir, errors)
    if errors:
        for item in errors:
            print("FAIL:", item)
        return 1
    print(f"PASS: {args.year} {'PDF 源文件配对' if args.check_sources else '年度结构' if args.check_year else '第' + str(args.question) + '题结构'}")
    print("注意：未自动核实电路图、电流方向、公式和官方解析语义；必须目视复验。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
