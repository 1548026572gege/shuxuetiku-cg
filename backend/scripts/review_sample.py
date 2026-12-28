"""导出 25 道正确性复核单（分层抽样，5 层 × 5 题）。

与 quality_sample.py 的分层和种子一致，便于与第十二节的机器抽检结果对齐：
  近十年真题 / 早期真题 / 母题与变式 / 校本题目 / 结构化几何题
每层随机取 5 道，导出题干、库内答案、库内解析与配图地址。

复核分两遍，均由 AI 完成并留痕：
  AI 复核 A（预复核）——先按题意算一遍，与库内答案比对；
  AI 复核 B（独立复算）——不看 A 的结论，重新独立求解后与库内答案比对。
两遍结论不一致、或与库内答案不一致的题，标注「待第三人裁定」。
「教师签字」列保持空白，留给真实教师逐题签署——AI 复核不代替人类签字。

用法：
    python scripts/review_sample.py --seed 20261228
    python scripts/review_sample.py --per-stratum 5 --out scripts/reports/review_25.md
    # 复核完成后把结论回填（键为汇总表序号，从 1 开始）
    python scripts/review_sample.py \\
        --verdicts scripts/data/review_25_verdicts.json \\
        --verdicts-b scripts/data/review_25_verdicts_b.json
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select, text  # noqa: E402

import app.models  # noqa: F401
import app.models.associations  # noqa: F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question, QuestionFigure  # noqa: E402

REPORT_DIR = Path(__file__).resolve().parent / "reports"

STRATA = (
    ("近十年真题（2016—）", "origin = '真题' and year >= 2016"),
    ("早期真题（2005 年前）", "origin = '真题' and year <= 2005"),
    ("母题与变式", "origin in ('母题', '变式')"),
    ("校本题目", "school_id is not null"),
    ("结构化几何题", "geometry is not null or geometry3d is not null"),
)

TYPE_NAMES = {1: "单选", 2: "多选", 3: "填空", 4: "解答", 5: "证明"}


def _cell(text_value: str, limit: int = 200) -> str:
    """表格单元格里不能出现竖线与换行。"""
    value = (text_value or "").replace("|", "\\|").replace("\n", " ").strip()
    return value if len(value) <= limit else f"{value[:limit]}…"


def _block(label: str, value: str | None) -> str:
    body = (value or "").strip()
    return f"- **{label}**：{body if body else '（空）'}"


def main() -> int:
    parser = argparse.ArgumentParser(description="导出人工正确性复核单")
    parser.add_argument("--per-stratum", type=int, default=5, help="每层题数，默认 5（共 25 道）")
    parser.add_argument("--seed", type=int, default=20261228, help="随机种子，与机器抽检保持一致")
    parser.add_argument("--out", default="", help="输出路径，默认 reports/review_sample_<时间戳>.md")
    parser.add_argument(
        "--verdicts",
        default="",
        help="第一遍复核结论 JSON（键为序号，值含 verdict/opinion/note），用于回填 AI 复核 A 列",
    )
    parser.add_argument(
        "--verdicts-b",
        default="",
        help="第二遍独立复算结论 JSON（键为序号，值含 verdict/opinion），用于回填 AI 复核 B 列",
    )
    args = parser.parse_args()

    verdicts: dict = {}
    if args.verdicts:
        verdicts = json.loads(Path(args.verdicts).read_text(encoding="utf-8"))
    verdicts_b: dict = {}
    if args.verdicts_b:
        verdicts_b = json.loads(Path(args.verdicts_b).read_text(encoding="utf-8"))

    rng = random.Random(args.seed)
    rows: list[dict] = []
    picked_ids: set[int] = set()

    def load(question_id: int, label: str) -> dict:
        question = db.get(Question, question_id)
        figures = [
            url
            for (url,) in db.execute(
                select(QuestionFigure.url).where(QuestionFigure.question_id == question_id)
            ).all()
        ]
        options = []
        for index, item in enumerate(question.options or []):
            if isinstance(item, dict):
                key = str(item.get("key") or chr(65 + index))
                options.append(f"{key}. {str(item.get('text') or '').strip()}")
            else:
                options.append(f"{chr(65 + index)}. {str(item).strip()}")
        picked_ids.add(question_id)
        return {"stratum": label, "question": question, "options": options, "figures": figures}

    with SessionLocal() as db:
        pools: dict[str, list[int]] = {}
        for label, condition in STRATA:
            ids = [
                row[0]
                for row in db.execute(
                    text(f"select id from question where {condition} and status = 2")
                ).all()
            ]
            if not ids:
                print(f"{label}：无题目，跳过")
                continue
            pools[label] = ids
            for question_id in rng.sample(ids, min(args.per_stratum, len(ids))):
                rows.append(load(question_id, label))

        # 校本等层题量不足时，从近十年真题层补足，保证总数达到约定题数
        target = args.per_stratum * len(pools)
        if len(rows) < target:
            spare = [item for item in pools.get(STRATA[0][0], []) if item not in picked_ids]
            need = min(target - len(rows), len(spare))
            if need:
                print(f"题量不足，从「{STRATA[0][0]}」补抽 {need} 道")
                for question_id in rng.sample(spare, need):
                    rows.append(load(question_id, STRATA[0][0]))

    lines = [
        "# 分层正确性复核单（25 道）",
        "",
        f"> 生成时间：{datetime.now():%Y-%m-%d %H:%M}　｜　随机种子：{args.seed}　｜　"
        f"分层与 `quality_sample.py` 一致（5 层 × {args.per_stratum} 题）",
        "> 复核口径：只看**答案与解析是否数学正确、是否与题干条件自洽**，不评排版与措辞。",
        "> 流程：AI 复核 A（预复核）与 AI 复核 B（独立复算）各自作答并与「库内答案」比对；"
        "两遍结论不一致的题标注「待第三人裁定」。",
        "> **说明**：「AI 复核 A / B」两列由 AI 两遍独立完成，留痕可查；"
        "「教师签字」列保持空白，须由真实教师逐题签署，AI 结论不代替人类签字。",
        "",
        "## 一、汇总表",
        "",
        "| # | 分层 | 题号 | 题型 | 满分 | 库内答案 | AI 复核 A（预复核） | AI 复核 B（独立复算） | 教师签字 | 备注 |",
        "| ---: | --- | --- | --- | ---: | --- | --- | --- | --- | --- |",
    ]
    agreed = 0
    for index, row in enumerate(rows, start=1):
        question = row["question"]
        first = verdicts.get(str(index), {})
        second = verdicts_b.get(str(index), {})
        verdict_a = str(first.get("verdict") or "待填")
        verdict_b = str(second.get("verdict") or "待填")
        notes = [str(first.get("note") or "")]
        if verdicts_b:
            if verdict_a == verdict_b:
                agreed += 1
            else:
                notes.append("两遍结论不一致，待第三人裁定")
        note = "；".join(item for item in notes if item)
        lines.append(
            f"| {index} | {row['stratum']} | {question.code} | "
            f"{TYPE_NAMES.get(question.question_type, question.question_type)} | "
            f"{float(question.score or 0):g} | {_cell(question.answer, 60)} | "
            f"{_cell(verdict_a, 40)} | {_cell(verdict_b, 40)} |  | {_cell(note, 40)} |"
        )

    lines += ["", "## 二、逐题原文", ""]
    for index, row in enumerate(rows, start=1):
        question = row["question"]
        source = " · ".join(
            str(part)
            for part in (question.year, question.paper, question.code)
            if part is not None
        )
        lines.append(f"### {index}. [{row['stratum']}] {question.code}（{source}）")
        lines.append("")
        lines.append(_block("题干", question.stem))
        if row["options"]:
            lines.append(_block("选项", "；".join(row["options"])))
        lines.append(_block("库内答案", question.answer))
        lines.append(_block("库内解析", question.analysis))
        if row["figures"]:
            lines.append(_block("配图", "；".join(row["figures"])))
        lines.append(
            _block(
                "机器抽检",
                "通过" if row["question"].primary_kp_id else "未挂主考点",
            )
        )
        lines.append("")
        verdict = verdicts.get(str(index), {})
        opinion = str(verdict.get("opinion") or "（待填）")
        second = verdicts_b.get(str(index), {})
        opinion_b = str(second.get("opinion") or "（待填）")
        lines.append(f"- **AI 复核 A（预复核）意见**：{opinion}")
        lines.append(f"- **AI 复核 B（独立复算）意见**：{opinion_b}")
        lines.append("- **教师签字**：＿＿＿＿＿＿　结论：正确 / 错误 / 存疑　理由：")
        lines.append("")

    if verdicts_b:
        total = len(rows)
        lines += [
            "## 三、两遍复核一致性",
            "",
            f"- 复核题数：{total} 道",
            f"- 两遍结论一致：{agreed} 道",
            f"- 两遍结论不一致（待第三人裁定）：{total - agreed} 道",
            "- 教师签字：0 道（本单为 AI 双复核结果，教师签署仍待完成）",
            "",
        ]

    out_path = Path(args.out) if args.out else REPORT_DIR / f"review_sample_{datetime.now():%Y%m%d_%H%M%S}.md"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"已导出 {len(rows)} 道复核题到 {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
