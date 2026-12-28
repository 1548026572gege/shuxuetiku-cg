"""内容质量抽检：分层随机取样 + 机器可判定检查。

检查项（可自动判定，不涉及数学正确性）：
  1. 答案、解析非空；解析不少于 10 字
  2. 分值为正且不超过 30 分
  3. 真题必须有年份、卷别与题号
  4. 单选题选项 4—5 个、非空且不重复（选项本身是图片的题跳过）
  5. 题干与解析中的 LaTeX 宏/`$` 配平，无残留排版命令
  6. 挂了配图的题，配图文件必须存在
  7. 题目必须挂主考点

用法：
    python scripts/quality_sample.py --per-stratum 10 --seed 20261228
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: F401
import app.models.associations  # noqa: F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question, QuestionFigure  # noqa: E402

REPORT_DIR = Path(__file__).resolve().parent / "reports"
FIGURE_DIR = Path(__file__).resolve().parents[1] / "app" / "static" / "figures"
LEFTOVER_PATTERN = re.compile(r"\\(section|label|item|begin\{document\}|end\{document\})")
OPTION_PLACEHOLDER = {"", "略", "-", "—"}

STRATA = (
    ("近十年真题（2016—）", "origin = '真题' and year >= 2016"),
    ("早期真题（2005 年前）", "origin = '真题' and year <= 2005"),
    ("母题与变式", "origin in ('母题', '变式')"),
    ("校本题目", "school_id is not null"),
    ("结构化几何题", "geometry is not null or geometry3d is not null"),
)


def _figure_exists(url: str) -> bool:
    """配图 URL 形如 /static/figures/2023/xxx.svg，映射到本地目录判断文件是否在。"""
    marker = "/static/figures/"
    relative = url.split(marker, 1)[1] if marker in url else url.lstrip("/")
    return (FIGURE_DIR / relative).exists()


def check(question: Question, figures: list[str]) -> list[str]:
    problems: list[str] = []
    stem = (question.stem or "").strip()
    answer = (question.answer or "").strip()
    analysis = (question.analysis or "").strip()

    if not answer:
        problems.append("缺答案")
    if len(analysis) < 10:
        problems.append("解析缺失或过短")
    if question.score is None or question.score <= 0 or question.score > 30:
        problems.append(f"分值异常({question.score})")
    if question.origin == "真题" and (not question.year or not question.paper or not question.code):
        problems.append("真题缺年份/卷别/题号")

    if question.question_type == 1:
        options = [str(item).strip() for item in (question.options or [])]
        if options and not all(item in OPTION_PLACEHOLDER for item in options):
            if not 4 <= len(options) <= 5:
                problems.append(f"单选选项数异常({len(options)})")
            filled = [item for item in options if item not in OPTION_PLACEHOLDER]
            if len(set(filled)) != len(filled):
                problems.append("选项重复")

    for field, text in (("题干", stem), ("解析", analysis)):
        if text.count("$") % 2:
            problems.append(f"{field} $ 不配平")
        if LEFTOVER_PATTERN.search(text):
            problems.append(f"{field}残留排版命令")

    if not 10 <= len(stem) <= 2000:
        problems.append(f"题干长度异常({len(stem)})")
    if figures and not all(_figure_exists(url) for url in figures):
        problems.append("配图文件缺失")
    if question.primary_kp_id is None:
        problems.append("未挂主考点")
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description="内容质量分层抽检")
    parser.add_argument("--per-stratum", type=int, default=10, help="每层抽样题数，默认 10")
    parser.add_argument("--seed", type=int, default=20261228, help="随机种子，保证可复现")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    samples: list[dict] = []
    with SessionLocal() as db:
        for label, condition in STRATA:
            ids = [
                row[0]
                for row in db.execute(
                    text_condition(condition)  # type: ignore[arg-type]
                ).all()
            ]
            if not ids:
                print(f"{label}：无题目，跳过")
                continue
            picked = rng.sample(ids, min(args.per_stratum, len(ids)))
            for question_id in picked:
                question = db.get(Question, question_id)
                figures = [
                    url
                    for (url,) in db.execute(
                        select(QuestionFigure.url).where(
                            QuestionFigure.question_id == question_id
                        )
                    ).all()
                ]
                problems = check(question, figures)
                samples.append(
                    {
                        "stratum": label,
                        "question_id": question_id,
                        "code": question.code,
                        "year": question.year,
                        "paper": question.paper,
                        "origin": question.origin,
                        "problems": problems,
                    }
                )

    total = len(samples)
    failed = [item for item in samples if item["problems"]]
    print(f"抽样 {total} 道（种子 {args.seed}），机器判定通过 {total - len(failed)} 道，"
          f"异常 {len(failed)} 道，合格率 {(total - len(failed)) / total:.1%}\n")

    by_stratum: dict[str, tuple[int, int]] = {}
    for item in samples:
        ok, count = by_stratum.get(item["stratum"], (0, 0))
        by_stratum[item["stratum"]] = (ok + (1 if not item["problems"] else 0), count + 1)
    for label, (ok, count) in by_stratum.items():
        print(f"  {label}: {ok}/{count} 通过")

    if failed:
        print("\n异常明细（需人工复核）：")
        for item in failed:
            print(f"  {item['code']:<28} {item['stratum']:<16} {'、'.join(item['problems'])}")

    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    report_path = REPORT_DIR / f"quality_sample_{datetime.now():%Y%m%d_%H%M%S}.json"
    report_path.write_text(
        json.dumps(
            {
                "seed": args.seed,
                "per_stratum": args.per_stratum,
                "total": total,
                "failed": len(failed),
                "by_stratum": {k: {"ok": v[0], "count": v[1]} for k, v in by_stratum.items()},
                "items": samples,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    print(f"\n报告已写入 {report_path}")
    return 0


def text_condition(condition: str):
    """把分层条件翻译成 id 查询。"""
    from sqlalchemy import text

    return text(f"select id from question where {condition} and status = 2")


if __name__ == "__main__":
    raise SystemExit(main())
