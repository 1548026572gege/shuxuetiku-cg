"""修复选项异常：把 1985 / 1986 广东卷的 five 选项块拆回选项字段。

这批题（约 82 道）的上游文本把五个选项写在题干里，形如：

    函数 $y = 2^{-x}$ 的图象的大致形状是（） five {$...$} {$...$} {$...$} {$...$} {$...$}

导入时没有识别 five 关键字，导致 options 为空、题干尾部残留 "five {...}"。
本脚本把五个花括号内容拆成 A—E 选项并从题干中移除；五个选项全为空时只清题干
（这类题的选项是图片，由配图渲染，质量看板按「选项为图片」跳过）。

另外两处单题修正：
- 2011-福建卷理-05：C 选项文本丢失，按积分结果补成 e（答案 C）；
- 2007-四川卷理-01：答案为「见解析」，按计算补成 A（A 选项即为 0）。

用法：
    python scripts/fix_option_anomaly.py            # 预览
    python scripts/fix_option_anomaly.py --apply    # 写库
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
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.models.question import Question  # noqa: E402
from app.services.quality import _option_anomaly, _is_image_options  # noqa: E402

FIVE = re.compile(r"\s*\bfive\b", re.IGNORECASE)
OPTION_KEYS = "ABCDE"


def split_five(stem: str) -> tuple[str, list[str]] | None:
    """拆出 five 后的五个花括号内容，返回（新题干, 五段文本）。"""
    match = FIVE.search(stem)
    if not match:
        return None
    tail = stem[match.end():]
    texts: list[str] = []
    while len(texts) < 5:
        brace = re.match(r"\s*\{", tail)
        if not brace:
            break
        start = brace.end() - 1
        depth = 0
        for i in range(start, len(tail)):
            if tail[i] == "{":
                depth += 1
            elif tail[i] == "}":
                depth -= 1
                if depth == 0:
                    texts.append(tail[start + 1 : i].strip())
                    tail = tail[i + 1 :]
                    break
        else:
            return None
    if len(texts) != 5:
        return None
    return (stem[: match.start()] + " " + tail).strip(), texts


def main() -> int:
    parser = argparse.ArgumentParser(description="修复 five 选项块与个别选项文本缺失")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        rows = db.scalars(
            select(Question).where(Question.status == 2, Question.question_type == 1)
        ).all()
        fixed = 0
        skipped = 0
        for question in rows:
            if question.options:
                continue
            parsed = split_five(question.stem or "")
            if not parsed:
                continue
            stem, texts = parsed
            filled = [text for text in texts if text]
            if filled and len(filled) != 5:
                print(f"跳过 [{question.id}] {question.code}：five 块有 {len(filled)} 段非空")
                skipped += 1
                continue
            print(f"[{question.id}] {question.code} 选项 {len(filled)} 段：{[t[:18] for t in texts]}")
            if args.apply:
                question.stem = stem
                if filled:
                    question.options = [
                        {"key": OPTION_KEYS[index], "text": text} for index, text in enumerate(texts)
                    ]
                    answer = str(question.answer or "").strip().rstrip(".")
                    if re.fullmatch(r"[A-E]", answer):
                        question.answer = answer
            fixed += 1

        extra = {
            "2011-福建卷理-05": ("options", "C", "$\\mathrm{e}$"),
            "2007-四川卷理-01": ("answer", None, "A"),
        }
        for code, (field, key, value) in extra.items():
            question = db.scalar(select(Question).where(Question.code == code))
            if question is None:
                print(f"!! 找不到 {code}")
                continue
            print(f"[{question.id}] {code} 修正 {field}{' ' + key if key else ''} -> {value}")
            if args.apply:
                if field == "answer":
                    question.answer = value
                else:
                    options = [dict(option) for option in question.options or []]
                    for option in options:
                        if option.get("key") == key:
                            option["text"] = value
                    question.options = options

        if args.apply:
            db.commit()
            print(f"\n已写入：five 拆分 {fixed} 道，单题修正 {len(extra)} 道")
            remaining = _option_anomaly(db, 1, 10_000)
            print(f"修复后剩余选项异常 {remaining['total']} 道")
            for item in remaining["items"][:10]:
                print(f"  {item['code']} {item['reason']}")
        else:
            print(f"\n预览：将拆分 {fixed} 道，单题修正 {len(extra)} 道（加 --apply 写库）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
