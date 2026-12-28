r"""按原卷核对 50 道复核单里两道存疑题，并修正库内数据。

1. `2023-全国乙卷理-01`：库内题干分母被录成 $2+2\mathrm{i}$，四个选项却对应原卷的
   $z=\frac{2+\mathrm{i}}{1+\mathrm{i}^{2}+\mathrm{i}^{5}}$、求共轭，导致按现稿无解；
   `answer` 字段也不是选项字母。按原卷恢复题干与选项（A $1-2\mathrm{i}$、B $1+2\mathrm{i}$、
   C $2-\mathrm{i}$、D $2+\mathrm{i}$），答案改为 B，解析重写为可复算步骤。
2. `2019-北京卷文-04`：程序框图题，原解析只写「按图中算式逐轮更新」未给初值与循环体，
   无法复算。按配图 SVG（`static/figures/2019/2019-北京卷文-04.svg`）读出初值 $k=1$、$s=1$，
   判断框 $k>3$？，循环体 $s=\frac{2s^{2}}{3s-2}$、$k=k+1$，逐轮代入得 $s$ 恒为 2，
   故答案 B 成立；解析补全为可逐轮验证的步骤，题干去掉「（配图见原卷）」占位。

用法：
    python scripts/fix_review_50_pending.py            # 预览
    python scripts/fix_review_50_pending.py --apply    # 写库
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

# 2023 全国乙卷理 1 的原卷题面与选项
COMPLEX_STEM = r"设 $z=\dfrac{2+\mathrm{i}}{1+\mathrm{i}^{2}+\mathrm{i}^{5}}$，则 $\bar{z}=$（）"
COMPLEX_OPTIONS = [
    {"key": "A", "text": r"$1-2\mathrm{i}$"},
    {"key": "B", "text": r"$1+2\mathrm{i}$"},
    {"key": "C", "text": r"$2-\mathrm{i}$"},
    {"key": "D", "text": r"$2+\mathrm{i}$"},
]
COMPLEX_ANALYSIS = (
    r"因为 $\mathrm{i}^{2}=-1$，$\mathrm{i}^{5}=\mathrm{i}$，所以 "
    r"$1+\mathrm{i}^{2}+\mathrm{i}^{5}=1-1+\mathrm{i}=\mathrm{i}$，"
    r"从而 $z=\dfrac{2+\mathrm{i}}{\mathrm{i}}="
    r"\dfrac{\left(2+\mathrm{i}\right)\left(-\mathrm{i}\right)}"
    r"{\mathrm{i}\cdot\left(-\mathrm{i}\right)}=1-2\mathrm{i}$，"
    r"故共轭复数 $\bar{z}=1+2\mathrm{i}$，选 B."
)

# 2019 北京卷文 4 的框图与逐轮计算
FLOW_STEM = r"执行如图所示的程序框图，输出的 $s$ 值为（）."
FLOW_ANALYSIS = (
    r"由框图读出初值 $k=1$、$s=1$，判断框为 $k>3$？，循环体为 "
    r"$s=\dfrac{2s^{2}}{3s-2}$ 与 $k=k+1$。" + "\n"
    r"$k=1$ 时 $1>3$ 不成立，$s=\dfrac{2\times1^{2}}{3\times1-2}=2$，$k=2$；" + "\n"
    r"$k=2$ 时 $2>3$ 不成立，$s=\dfrac{2\times2^{2}}{3\times2-2}=2$，$k=3$；" + "\n"
    r"$k=3$ 时 $3>3$ 不成立，$s=\dfrac{2\times2^{2}}{3\times2-2}=2$，$k=4$；" + "\n"
    r"$k=4$ 时 $4>3$ 成立，输出 $s=2$。" + "\n"
    r"（$s=2$ 是不动点：$\dfrac{2\times2^{2}}{3\times2-2}=2$，此后每轮取值不变。）" + "\n"
    r"故选 B。"
)

NOTE_COMPLEX = "复核修正：按原卷恢复 2023 全国乙卷理 1 题干与选项，答案改为 B"
NOTE_FLOW = "复核修正：补全程序框图初值与循环体，解析可逐轮复算"


def main() -> int:
    parser = argparse.ArgumentParser(description="核对并修正两道存疑题")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    args = parser.parse_args()

    changed = 0
    with SessionLocal() as db:
        question = db.scalar(select(Question).where(Question.code == "2023-全国乙卷理-01"))
        if question is None:
            print("!! 找不到 2023-全国乙卷理-01")
        else:
            print(f"[{question.id}] 2023-全国乙卷理-01")
            print(f"    stem: {question.stem!r}")
            print(f"       -> {COMPLEX_STEM!r}")
            print(f"    options: {question.options}")
            print(f"       -> {COMPLEX_OPTIONS}")
            print(f"    answer: {question.answer!r} -> 'B'")
            if args.apply:
                question.stem = COMPLEX_STEM
                question.options = COMPLEX_OPTIONS
                question.answer = "B"
                question.analysis = COMPLEX_ANALYSIS
                add_version(db, question, None, NOTE_COMPLEX)
                changed += 1

        question = db.scalar(select(Question).where(Question.code == "2019-北京卷文-04"))
        if question is None:
            print("!! 找不到 2019-北京卷文-04")
        else:
            print(f"\n[{question.id}] 2019-北京卷文-04")
            print(f"    stem: {question.stem!r}")
            print(f"       -> {FLOW_STEM!r}")
            print(f"    answer: {question.answer!r}（保持不变，补齐解析依据）")
            print(f"    options: {question.options}")
            if args.apply:
                question.stem = FLOW_STEM
                question.analysis = FLOW_ANALYSIS
                for item in db.scalars(
                    select(PaperItem).where(PaperItem.question_id == question.id)
                ).all():
                    if item.question_type != question.question_type:
                        item.question_type = question.question_type
                add_version(db, question, None, NOTE_FLOW)
                changed += 1

        if args.apply:
            db.commit()
            print(f"\n已写入 {changed} 道")
        else:
            print(f"\n预览：将修改 {changed or 2} 道（加 --apply 写库）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
