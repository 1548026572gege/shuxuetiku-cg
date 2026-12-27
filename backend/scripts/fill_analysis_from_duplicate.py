"""用同题干、同选项、同答案的已解析题目回填缺失解析。

用法：
    python scripts/fill_analysis_from_duplicate.py --dry-run
    python scripts/fill_analysis_from_duplicate.py

判定口径（三条同时满足才回填，避免抄错题）：
- 题干去掉全部空白后完全相同；
- 选项结构完全一致（JSON 逐项相同，都为空的客观题也算一致）；
- 答案去空白与首尾标点后相同。

候选来源按「同年优先 → 题目 id 较小」排序取第一条；只补解析为空的已发布题目，
不改题干、选项、答案，也不新增题目。
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question  # noqa: E402

PUBLISHED = 2
SPACE_RE = re.compile(r"\s+")
ANSWER_TRIM = "。.，,；;"


def stem_key(text: str | None) -> str:
    return SPACE_RE.sub("", text or "")


def answer_key(text: str | None) -> str:
    return SPACE_RE.sub("", text or "").strip(ANSWER_TRIM)


def options_key(options: list[dict] | None) -> str:
    if not options:
        return ""
    return "|".join(f"{item.get('key')}::{item.get('text')}" for item in options)


def main() -> int:
    parser = argparse.ArgumentParser(description="用同题干的已解析题目回填缺失解析")
    parser.add_argument("--dry-run", action="store_true", help="只打印回填计划，不写库")
    args = parser.parse_args()

    with SessionLocal() as db:
        questions = db.scalars(select(Question).where(Question.status == PUBLISHED).order_by(Question.id)).all()
        with_analysis: dict[tuple[str, str, str], list[Question]] = {}
        for q in questions:
            if not (q.analysis or "").strip():
                continue
            key = (stem_key(q.stem), options_key(q.options), answer_key(q.answer))
            with_analysis.setdefault(key, []).append(q)

        plan: list[tuple[Question, Question]] = []
        for q in questions:
            if (q.analysis or "").strip():
                continue
            key = (stem_key(q.stem), options_key(q.options), answer_key(q.answer))
            candidates = [c for c in with_analysis.get(key, []) if c.id != q.id]
            if not candidates:
                continue
            # 同年优先，其次取 id 较小的，保证可重复执行得到同一结果
            candidates.sort(key=lambda c: (c.year != q.year, c.id))
            plan.append((q, candidates[0]))

        print(f"待回填 {len(plan)} 道")
        for q, src in plan:
            print(f"  {q.code} ({q.year}) ← {src.code} ({src.year}, {len(src.analysis or '')} 字)")

        if args.dry_run or not plan:
            return 0

        for q, src in plan:
            q.analysis = src.analysis
        db.commit()
        print(f"已回填 {len(plan)} 道")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
