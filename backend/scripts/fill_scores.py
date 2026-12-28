"""题库分值补齐：按题型统一口径回填 `question.score`。

口径（与阅卷台、整卷模拟保持一致，可参数覆盖）：
- 客观题（单选 1 / 多选 2 / 填空 3）固定 5 分；
- 主观题（解答 4 / 证明 5 / 应用题 6）默认 12 分——全国卷 5 道解答题共 60 分、新高考 6 道共 70 分，
  均值都在 12 分附近，比统一 10 分更接近真实卷面。

注意：这是「统一口径」而非真值。真实高考卷各解答题分值并不相同（常见 10/12/15/17 分），
需要按原卷校准时，可先用 --subjective 调整，或后续按卷别单独覆盖。

用法：
    python scripts/fill_scores.py            # 只预览，不改数据
    python scripts/fill_scores.py --apply    # 实际写入
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from app.core.constants import QUESTION_TYPES  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402

OBJECTIVE_TYPES = (1, 2, 3)


def summarize(db, objective: float, subjective: float) -> dict:
    rows = db.execute(
        text(
            "select question_type, count(*) as total, "
            "sum(case when score is null then 1 else 0 end) as missing "
            "from question group by question_type order by question_type"
        )
    ).all()
    by_type = []
    change_total = 0
    for question_type, total, missing in rows:
        score = objective if question_type in OBJECTIVE_TYPES else subjective
        change_total += int(missing or 0)
        by_type.append(
            {
                "question_type": question_type,
                "label": QUESTION_TYPES.get(question_type, "未知"),
                "total": int(total),
                "missing": int(missing or 0),
                "fill_with": score,
            }
        )
    years = db.execute(
        text(
            "select year, count(*) as missing from question where score is null "
            "group by year order by missing desc limit 10"
        )
    ).all()
    return {
        "by_type": by_type,
        "change_total": change_total,
        "top_years": [{"year": year, "missing": int(missing)} for year, missing in years],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="按题型统一口径补齐题目分值")
    parser.add_argument("--apply", action="store_true", help="实际写入（默认只预览）")
    parser.add_argument("--objective", type=float, default=5.0, help="客观题分值，默认 5")
    parser.add_argument("--subjective", type=float, default=12.0, help="主观题分值，默认 12")
    args = parser.parse_args()

    with SessionLocal() as db:
        before = summarize(db, args.objective, args.subjective)

        print("题型分布（总数 / 缺分值 / 将填入）")
        for item in before["by_type"]:
            print(
                f"  {item['question_type']} {item['label']}: "
                f"{item['total']} / {item['missing']} / {item['fill_with']:g}"
            )
        print(f"\n待补共 {before['change_total']} 道")
        if before["top_years"]:
            preview = "、".join(f"{row['year']}({row['missing']})" for row in before["top_years"])
            print(f"缺失最多的年份：{preview}")

        if not args.apply:
            print("\n预览模式：未修改数据。确认口径后加 --apply 写入。")
            return 0

        affected = 0
        for question_type in OBJECTIVE_TYPES:
            result = db.execute(
                text(
                    "update question set score = :score "
                    "where score is null and question_type = :question_type"
                ),
                {"score": args.objective, "question_type": question_type},
            )
            affected += result.rowcount or 0
        result = db.execute(
            text(
                "update question set score = :score "
                "where score is null and question_type not in (1, 2, 3)"
            ),
            {"score": args.subjective},
        )
        affected += result.rowcount or 0
        db.commit()

        after = summarize(db, args.objective, args.subjective)
        print(f"\n已写入 {affected} 道；剩余缺分值 {after['change_total']} 道")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
