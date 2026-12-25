"""把题库里的真题卷按「年份 + 卷别」导出为 PDF，输出到项目根目录的 pdf/ 下。

用法：
    python scripts/export_paper_pdfs.py
    python scripts/export_paper_pdfs.py --year 2024        # 只导出某一年
    python scripts/export_paper_pdfs.py --version analysis # 解析版
    python scripts/export_paper_pdfs.py --overwrite        # 重导已有文件

依赖：后端服务需在运行（页面引用 /static/katex 与 /static/figures），
      本机需有 Chromium 内核浏览器（见 app/services/pdf.py）。
"""

from __future__ import annotations

import argparse
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
PDF_DIR = PROJECT_ROOT / "pdf"

sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.core.config import settings  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question, QuestionFigure  # noqa: E402
from app.services.paper_export import build_paper_html  # noqa: E402
from app.services.pdf import html_to_pdf  # noqa: E402

# 真题本身不带分值，按题型给一个通行分值，方便卷面统计总分
DEFAULT_SCORE = {1: 5, 2: 5, 3: 5, 4: 12, 5: 12, 6: 12}
UNSAFE = re.compile(r'[\\/:*?"<>|]')


def safe_name(text: str) -> str:
    return UNSAFE.sub("_", text).strip() or "未命名"


def collect_groups(year: int | None) -> dict[tuple[int, str], list[Question]]:
    with SessionLocal() as db:
        stmt = select(Question).where(Question.origin == "真题")
        if year:
            stmt = stmt.where(Question.year == year)
        stmt = stmt.order_by(Question.year, Question.paper, Question.code)
        groups: dict[tuple[int, str], list[Question]] = {}
        for question in db.scalars(stmt).all():
            groups.setdefault((question.year, question.paper or "未标注卷别"), []).append(question)
        return groups


def load_figures(question_ids: list[int]) -> dict[int, list[str]]:
    base = settings.API_BASE_URL.rstrip("/")
    result: dict[int, list[str]] = {}
    if not question_ids:
        return result
    with SessionLocal() as db:
        rows = db.execute(
            select(QuestionFigure.question_id, QuestionFigure.url)
            .where(QuestionFigure.question_id.in_(question_ids))
            .order_by(QuestionFigure.question_id, QuestionFigure.sort_order, QuestionFigure.id)
        ).all()
    for question_id, url in rows:
        result.setdefault(question_id, []).append(f"{base}{url}")
    return result


def export_one(key: tuple[int, str], questions: list[Question], version: str, overwrite: bool) -> str:
    year, paper = key
    target = PDF_DIR / str(year) / f"{safe_name(paper)}.pdf"
    if target.exists() and not overwrite:
        return f"跳过 {target.relative_to(PROJECT_ROOT)}"

    figures = load_figures([q.id for q in questions])
    items = []
    total = 0
    for question in questions:
        score = DEFAULT_SCORE.get(question.question_type, 5)
        total += score
        items.append(
            SimpleNamespace(question=question, score=score, question_type=question.question_type)
        )
    paper_obj = SimpleNamespace(
        title=f"{year} 年{paper}",
        subtitle="高考数学真题",
        duration=None,
        stage=None,
        question_count=len(items),
        total_score=total,
        items=items,
    )
    html = build_paper_html(
        paper_obj, version, f"{settings.API_BASE_URL.rstrip('/')}/static/katex", figures
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / "paper.html"
        page.write_text(html, encoding="utf-8")
        data = html_to_pdf(page.as_uri())
    target.write_bytes(data)
    return f"完成 {target.relative_to(PROJECT_ROOT)}（{len(items)} 题，{len(data) // 1024} KB）"


def main() -> int:
    parser = argparse.ArgumentParser(description="导出真题卷 PDF")
    parser.add_argument("--year", type=int, default=0, help="只导出指定年份")
    parser.add_argument(
        "--version", default="question", choices=["question", "answer", "analysis"]
    )
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()

    groups = collect_groups(args.year or None)
    if not groups:
        print("没有找到真题")
        return 0
    total_questions = sum(len(v) for v in groups.values())
    print(f"共 {len(groups)} 套真题卷、{total_questions} 道题，开始导出 {args.version} 版 PDF")
    PDF_DIR.mkdir(parents=True, exist_ok=True)

    keys = sorted(groups)
    done = 0
    with ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
        futures = [
            pool.submit(export_one, key, groups[key], args.version, args.overwrite)
            for key in keys
        ]
        for future in futures:
            try:
                message = future.result()
            except Exception as exc:  # noqa: BLE001
                print(f"[失败] {exc}")
                continue
            done += 1
            print(f"[{done}/{len(keys)}] {message}")

    print(f"完成：{done} 套，输出目录 {PDF_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
