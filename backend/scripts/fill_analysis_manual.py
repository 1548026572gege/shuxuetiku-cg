"""按题号批量写入人工/AI 补写的解析。

输入为纯文本，每题一段，以 `### 题号` 开头：

    ### 2019-全国I卷理-01
    由题意……所以选 C。
    ### 2019-全国I卷理-02
    ……

用法：
    python scripts/fill_analysis_manual.py --file D:\\tmp\\batch_01.txt --dry-run
    python scripts/fill_analysis_manual.py --file D:\\tmp\\batch_01.txt

只写入解析为空的已发布题目；题号不存在、已有解析、或正文去空白后不足
SHORT_ANALYSIS_MIN 字的条目跳过并在末尾汇总，不覆盖任何已有解析。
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
SHORT_ANALYSIS_MIN = 20
SPACE_RE = re.compile(r"\s+")
HEADER_RE = re.compile(r"^###\s+(\S+)\s*$", re.M)


def parse_blocks(text: str) -> dict[str, str]:
    """把 `### 题号` 分段的文本拆成 {题号: 正文}。"""
    matches = list(HEADER_RE.finditer(text))
    blocks: dict[str, str] = {}
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        blocks[m.group(1)] = text[m.end() : end].strip()
    return blocks


def main() -> int:
    parser = argparse.ArgumentParser(description="按题号批量写入补写的解析")
    parser.add_argument("--file", required=True, help="解析文本文件路径")
    parser.add_argument("--dry-run", action="store_true", help="只打印写入计划，不写库")
    args = parser.parse_args()

    blocks = parse_blocks(Path(args.file).read_text(encoding="utf-8"))
    print(f"解析文件共 {len(blocks)} 段")

    written = skipped_existing = skipped_short = 0
    missing_codes: list[str] = []
    with SessionLocal() as db:
        for code, body in blocks.items():
            q = db.scalar(select(Question).where(Question.code == code))
            if q is None:
                missing_codes.append(code)
                continue
            if q.status != PUBLISHED:
                missing_codes.append(f"{code}(未发布)")
                continue
            if (q.analysis or "").strip():
                skipped_existing += 1
                continue
            if len(SPACE_RE.sub("", body)) < SHORT_ANALYSIS_MIN:
                skipped_short += 1
                print(f"  过短跳过：{code}（{len(SPACE_RE.sub('', body))} 字）")
                continue
            if args.dry_run:
                print(f"  将写入：{code}（{len(SPACE_RE.sub('', body))} 字）")
            else:
                q.analysis = body
            written += 1
        if not args.dry_run:
            db.commit()
    print(
        f"写入 {written} 道；已有解析跳过 {skipped_existing}；过短跳过 {skipped_short}；"
        f"题号异常 {len(missing_codes)}"
    )
    if missing_codes:
        print("题号异常：", ", ".join(missing_codes[:20]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
