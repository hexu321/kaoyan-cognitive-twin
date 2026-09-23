#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Render every page of a problem/solution PDF pair and write a manifest."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys


def source_id(pdf_path: Path) -> str:
    stem = re.sub(r"[^0-9A-Za-z._-]+", "_", pdf_path.stem).strip("._-") or "pdf"
    digest = hashlib.sha1(str(pdf_path.resolve()).encode("utf-8")).hexdigest()[:8]
    return f"{stem[:48]}_{digest}"


def render(pdf_path: Path, output_dir: Path, prefix: str, dpi: int) -> list[str]:
    try:
        import fitz
    except ImportError as exc:
        raise RuntimeError("缺少 PyMuPDF。请使用已安装 fitz 的 Python 解释器运行。") from exc

    document = fitz.open(pdf_path)
    pages: list[str] = []
    try:
        for index in range(document.page_count):
            filename = f"{prefix}_Page_{index + 1}.png"
            page = document.load_page(index)
            page.get_pixmap(dpi=dpi).save(output_dir / filename)
            pages.append(filename)
    finally:
        document.close()
    return pages


def main() -> int:
    parser = argparse.ArgumentParser(description="渲染数学真题和解析 PDF 的全部页面")
    parser.add_argument("--problem-pdf", required=True, type=Path)
    parser.add_argument("--solution-pdf", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path, help="本次运行专用的临时工作目录")
    parser.add_argument("--dpi", type=int, default=200)
    args = parser.parse_args()

    for label, pdf_path in (("真题", args.problem_pdf), ("解析", args.solution_pdf)):
        if not pdf_path.is_file():
            parser.error(f"{label} PDF 不存在或不是文件：{pdf_path}")
    if args.dpi <= 0:
        parser.error("--dpi 必须为正整数")

    output_dir = args.out.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    problem_path = args.problem_pdf.resolve()
    solution_path = args.solution_pdf.resolve()
    problem_pages = render(problem_path, output_dir, f"Prob_{source_id(problem_path)}", args.dpi)
    solution_pages = render(solution_path, output_dir, f"Sol_{source_id(solution_path)}", args.dpi)
    manifest = {
        "problem_pdf": str(problem_path),
        "solution_pdf": str(solution_path),
        "assets_dir": str(output_dir),
        "problem_pages": problem_pages,
        "solution_pages": solution_pages,
    }
    manifest_path = output_dir / "render_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"真题页数：{len(problem_pages)}")
    print(f"解析页数：{len(solution_pages)}")
    print(f"render manifest：{manifest_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
