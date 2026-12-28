"""盘点客观题答案能否机判（只读，不改库）。

客观题指单选（1）、多选（2）、填空（3）。判分逻辑见 `app.services.judge`：
选择题取答案里的 A—E 字母比对，填空题对答案做文本归一化后比对，其余返回 None。
所以下面三类题在作答后拿不到对错：

1. `choice_answer_text`：选择题答案写成了选项原文或「无正确选项」等描述，不含字母；
   其中答案文本与某个选项一致时可直接换成选项字母（`matched`），否则要对照原卷（`unmatched`）。
2. `choice_no_options`：选择题没有选项，多半是填空题被标成了单选。
3. `fill_placeholder`：填空题答案是「见解析」等占位，真实答案在解析里或原卷上。

选项为图片的题（有配图且选项文本为空/占位符）不计入选项异常，与质量看板口径一致。

用法：
    python scripts/audit_answer_machineable.py              # 打印统计与样本
    python scripts/audit_answer_machineable.py --csv out.csv  # 另导出全量清单
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question, QuestionFigure  # noqa: E402
from app.services.judge import normalize_fill  # noqa: E402

PUBLISHED = 2
CHOICE_TYPES = (1, 2)
FILL_TYPE = 3
# 答案里算作「有字母」的区间，与 judge 的判分范围一致
LETTER = re.compile(r"[A-E]")
# 上游把选项写成图片占位符时残留的文本，如 "[width=0.15 ]"
IMAGE_PLACEHOLDER = re.compile(r"^\[[^\]]*\]$")
# 填空题答案里的占位说法
PLACEHOLDERS = ("见解析", "见答案", "略", "无答案", "答案见")
SAMPLE_ROWS = 8


def option_texts(options: list | None) -> list[str]:
    texts: list[str] = []
    for option in options or []:
        text = str(option.get("text") or "").strip() if isinstance(option, dict) else str(option).strip()
        texts.append(text)
    return texts


def is_image_options(options: list | None, figure_urls: list[str]) -> bool:
    """有配图且选项文本全为空或占位符时，视为「选项是图片」。"""
    if not figure_urls:
        return False
    texts = option_texts(options)
    return all((not text) or IMAGE_PLACEHOLDER.match(text) for text in texts)


def match_option(answer: str, options: list | None) -> str | None:
    """答案文本与唯一选项一致时返回该选项字母，否则 None。"""
    target = normalize_fill(answer.rstrip(".．。"))
    if not target:
        return None
    hits: list[str] = []
    for index, text in enumerate(option_texts(options)):
        if not text or normalize_fill(text) != target:
            continue
        option = options[index] if isinstance(options[index], dict) else {}
        hits.append(str(option.get("key") or chr(ord("A") + index)))
    return hits[0] if len(hits) == 1 else None


def classify_issue(question: Question, figure_urls: list[str]) -> tuple[str, str] | None:
    """返回 (问题类型, 说明)；无问题返回 None。"""
    answer = (question.answer or "").strip()
    if question.question_type in CHOICE_TYPES:
        if not question.options and not is_image_options(question.options, figure_urls):
            return "choice_no_options", "选择题无选项"
        if not LETTER.search(answer.upper()):
            key = match_option(answer, question.options)
            if key:
                return "choice_answer_text", f"matched:{key}"
            return "choice_answer_text", "unmatched"
    elif question.question_type == FILL_TYPE:
        if not answer:
            return "fill_placeholder", "答案为空"
        if any(word in answer for word in PLACEHOLDERS):
            return "fill_placeholder", f"占位：{answer[:20]}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="盘点客观题答案的可机判情况（只读）")
    parser.add_argument("--csv", help="导出全量清单到指定文件")
    args = parser.parse_args()

    figures: dict[int, list[str]] = {}
    with SessionLocal() as db:
        for question_id, url in db.execute(
            select(QuestionFigure.question_id, QuestionFigure.url)
        ).all():
            figures.setdefault(question_id, []).append(url)

        rows = db.execute(
            select(Question)
            .where(Question.status == PUBLISHED, Question.question_type.in_((1, 2, 3)))
            .order_by(Question.id)
        ).scalars().all()

    buckets: dict[str, list[tuple[Question, str]]] = {}
    for question in rows:
        hit = classify_issue(question, figures.get(question.id, []))
        if hit is None:
            continue
        kind, reason = hit
        buckets.setdefault(kind, []).append((question, reason))

    total = len(rows)
    machineable = total - sum(len(items) for items in buckets.values())
    print(f"客观题合计 {total} 道，可机判 {machineable} 道"
          f"（{machineable / total:.2%}），异常 {total - machineable} 道\n")
    for kind in ("choice_answer_text", "choice_no_options", "fill_placeholder"):
        items = buckets.get(kind, [])
        if kind == "choice_answer_text":
            matched = [item for item in items if item[1].startswith("matched:")]
            print(f"{kind}: {len(items)} 道（可直接换字母 {len(matched)} 道，需核对 {len(items) - len(matched)} 道）")
        else:
            print(f"{kind}: {len(items)} 道")
        for question, reason in items[:SAMPLE_ROWS]:
            print(f"  [{question.id}] {question.code} 题型 {question.question_type} {reason}"
                  f" | 答案 {question.answer!r}"[:120])
        if len(items) > SAMPLE_ROWS:
            print(f"  … 其余 {len(items) - SAMPLE_ROWS} 道见清单")
        print()

    if args.csv:
        path = Path(args.csv)
        with path.open("w", newline="", encoding="utf-8-sig") as handle:
            writer = csv.writer(handle)
            writer.writerow(["问题类型", "说明", "题号", "编号", "题型", "答案", "选项数", "题干摘要"])
            for kind in ("choice_answer_text", "choice_no_options", "fill_placeholder"):
                for question, reason in buckets.get(kind, []):
                    writer.writerow([
                        kind,
                        reason,
                        question.id,
                        question.code,
                        question.question_type,
                        (question.answer or "").replace("\n", " "),
                        len(question.options or []),
                        " ".join((question.stem or "").split())[:60],
                    ])
        print(f"清单已导出：{path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
