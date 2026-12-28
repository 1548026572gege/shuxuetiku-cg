"""修正 25 道复核单暴露的两处数据瑕疵。

1. 2016-四川卷理-12：answer 字段是「见解析」，真实答案 $\\dfrac{3}{2}$ 落在题干尾部
   的花括号里（`...是＿＿＿. {$\\dfrac{3}{2}$}`）。本题为填空题，答案必须可机判，
   故把答案回填到 answer 字段并从题干移除残留花括号。
2. 变式-数列-04、变式-导数-02：题干是求值/求区间的解答题、无选项，题型却记为
   单选（1），会让作答与批改走错分支，改为解答（4）。

两处改动都先打印原值，写入时给每道题留一版 question_version 快照；
被试卷引用时同步 paper_item.question_type（本次三题均未被引用，脚本仍做兜底）。

用法：
    python scripts/fix_review_defects.py            # 预览
    python scripts/fix_review_defects.py --apply    # 写库
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.paper import PaperItem  # noqa: E402
from app.models.question import Question  # noqa: E402
from app.services.audit import add_version  # noqa: E402

# 填空题答案字段回填：(题号, 新答案, 题干尾部待清理的残留)
ANSWER_FIXES = (
    ("2016-四川卷理-12", "$\\dfrac{3}{2}$", "{$\\dfrac{3}{2}$}"),
)

# 题型纠正：解答题（4）
TYPE_FIXES = ("变式-数列-04", "变式-导数-02")


def main() -> int:
    parser = argparse.ArgumentParser(description="修正复核单暴露的答案字段缺失与题型标签错误")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    args = parser.parse_args()

    changed = 0
    with SessionLocal() as db:
        for code, answer, residue in ANSWER_FIXES:
            question = db.scalar(select(Question).where(Question.code == code))
            if question is None:
                print(f"!! 找不到 {code}")
                continue
            stem = question.stem or ""
            cleaned = stem.replace(residue, "").rstrip()
            print(f"[{question.id}] {code}")
            print(f"    answer: {question.answer!r} -> {answer!r}")
            print(f"    stem 残留 {residue!r} 移除后尾部：…{cleaned[-40:]!r}")
            if args.apply:
                question.answer = answer
                question.stem = cleaned
                add_version(db, question, None, "复核修正：回填填空题答案并清理题干残留")
                changed += 1

        for code in TYPE_FIXES:
            question = db.scalar(select(Question).where(Question.code == code))
            if question is None:
                print(f"!! 找不到 {code}")
                continue
            print(f"[{question.id}] {code} 题型 {question.question_type} -> 4（解答）")
            if args.apply:
                question.question_type = 4
                for item in db.scalars(
                    select(PaperItem).where(PaperItem.question_id == question.id)
                ).all():
                    if item.question_type != 4:
                        print(f"    同步试卷项 #{item.id} 题型 {item.question_type} -> 4")
                        item.question_type = 4
                add_version(db, question, None, "复核修正：题型由单选改为解答")
                changed += 1

        if args.apply:
            db.commit()
            print(f"\n已写入 {changed} 道")
        else:
            planned = len(ANSWER_FIXES) + len(TYPE_FIXES)
            print(f"\n预览：将修改 {planned} 道（加 --apply 写库）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
