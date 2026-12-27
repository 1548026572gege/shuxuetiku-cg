"""按规则化模型重估真题难度（P2 难度校准）。

实测样本不足时的替代口径：难度 = 章节先验 + 题号位置 + 题型 + 解析长度。

- 章节先验：按第三级考点向上归到章（集合 1.5 … 解析几何综合 4.5）；
- 题号位置：同一套卷、同一题型内按题号排名取百分位，越靠后越难；
- 题型：多选 / 解答比单选高一档；
- 解析长度：解析越长通常步骤越多。

样本 ≥5 的题不参与（保留实测正确率校准通道）。结果先 dry-run 打印分布对照，
加 --apply 才写库，并为每道变更题写一条 question_version 快照。

用法：
    python scripts/calibrate_difficulty.py            # 预览
    python scripts/calibrate_difficulty.py --apply    # 写库
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import func, select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.models.knowledge import KnowledgePoint  # noqa: E402
from app.models.learning import UserAnswer  # noqa: E402
from app.models.question import Question  # noqa: E402
from app.services.audit import add_version  # noqa: E402

TYPE_NAME = {1: "单选", 2: "多选", 3: "填空", 4: "解答", 5: "其他"}
TYPE_ADJ = {1: -0.3, 2: 0.3, 3: 0.0, 4: 0.7, 5: 0.7}
CHAPTER_PRIOR = {
    "集合": 1.5,
    "常用逻辑用语": 2.0,
    "不等式性质与比较大小": 2.0,
    "一元二次函数与不等式": 2.0,
    "基本不等式": 2.5,
    "函数的概念与表示": 2.0,
    "函数的性质": 2.5,
    "基本初等函数": 2.5,
    "函数与方程": 3.0,
    "导数的概念与运算": 2.5,
    "导数与函数性质": 3.5,
    "导数与不等式": 4.5,
    "三角函数": 2.5,
    "解三角形": 2.5,
    "平面向量": 2.0,
    "复数": 1.5,
    "数列概念与通项": 2.5,
    "等差与等比数列": 3.0,
    "数列求和": 3.0,
    "数列综合": 4.0,
    "空间几何体": 2.5,
    "空间位置关系": 3.0,
    "空间向量与角度": 3.5,
    "立体几何综合": 4.0,
    "直线与圆": 2.5,
    "椭圆": 3.5,
    "双曲线": 4.0,
    "抛物线": 3.5,
    "解析几何综合": 4.5,
    "计数原理": 2.5,
    "概率": 2.5,
    "统计": 2.0,
    "概率统计综合": 3.5,
    "极坐标与参数方程": 3.0,
    "绝对值不等式与证明": 3.0,
    "旧大纲已删减内容": 2.5,
}
DEFAULT_PRIOR = 2.5
CODE_NO = re.compile(r"-(\d+)$")
CALIBRATE_MIN = 5
NOTE = "按题号位置/题型/章节/解析长度重估难度（P2 规则化校准）"


def analysis_adj(length: int) -> float:
    if length < 40:
        return -0.3
    if length < 100:
        return -0.1
    if length < 250:
        return 0.0
    if length < 500:
        return 0.2
    return 0.4


def to_level(score: float) -> int:
    if score < 1.15:
        return 1
    if score < 2.35:
        return 2
    if score < 3.5:
        return 3
    if score < 4.75:
        return 4
    return 5


def score_of(question: Question, chapter: str | None, percentile: float) -> float:
    """章节先验 + 题型 + 题号位置 + 解析长度，得到连续难度分。"""
    score = CHAPTER_PRIOR.get(chapter, DEFAULT_PRIOR)
    score += TYPE_ADJ.get(question.question_type, 0.0)
    score += (percentile - 0.5) * 1.2
    if percentile >= 0.9:
        score += 0.4
    elif percentile <= 0.1:
        score -= 0.4
    score += analysis_adj(len(question.analysis or ""))
    return score


def main() -> int:
    parser = argparse.ArgumentParser(description="规则化难度校准")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        nodes = {node.id: node for node in db.scalars(select(KnowledgePoint)).all()}

        def chapter_of(kp_id: int | None) -> str | None:
            node = nodes.get(kp_id) if kp_id else None
            while node is not None and node.level > 2:
                node = nodes.get(node.parent_id)
            return node.name if node is not None else None

        measured = {
            qid: count
            for qid, count in db.execute(
                select(UserAnswer.question_id, func.count())
                .where(UserAnswer.is_correct.is_not(None))
                .group_by(UserAnswer.question_id)
                .having(func.count() >= CALIBRATE_MIN)
            ).all()
        }

        questions = db.scalars(
            select(Question).where(Question.origin == "真题", Question.status == 2)
        ).all()

        groups: dict[tuple, list[Question]] = defaultdict(list)
        for question in questions:
            match = CODE_NO.search(question.code or "")
            groups[(question.year, question.paper, question.question_type)].append(question)
        rank_of: dict[int, float] = {}
        for members in groups.values():
            members.sort(key=lambda q: int(CODE_NO.search(q.code).group(1)))
            total = len(members)
            for index, question in enumerate(members):
                rank_of[question.id] = index / max(1, total - 1)

        planned: list[tuple[Question, int, int]] = []
        for question in questions:
            if question.id in measured or question.question_type == 5:
                continue
            chapter = chapter_of(question.primary_kp_id)
            percentile = rank_of.get(question.id, 0.5)
            level = to_level(score_of(question, chapter, percentile))
            if question.question_type == 4:
                level = max(2, level)
            if level != question.difficulty:
                planned.append((question, question.difficulty, level))

        matrix = Counter((old, new) for _q, old, new in planned)
        print(f"参与题 {len(questions)}，拟调整 {len(planned)} 道（实测样本足够的 {len(measured)} 道保留）")
        print("难度迁移（旧→新）：")
        for (old, new), count in sorted(matrix.items()):
            print(f"  {old} -> {new}: {count}")
        final = Counter(q.difficulty for q in questions)
        for question, old, new in planned:
            final[old] -= 1
            final[new] += 1
        print("调整后分布：", {level: final.get(level, 0) for level in range(1, 6)})

        print("\n抽样（每种难度 3 道）：")
        shown = Counter()
        for question, old, new in planned:
            if shown[new] >= 3:
                continue
            shown[new] += 1
            print(
                f"  [{new}] {question.code} {TYPE_NAME.get(question.question_type, '')} "
                f"{chapter_of(question.primary_kp_id)} {old}->{new} | {(question.stem or '')[:46]}"
            )

        if args.apply and planned:
            for question, _old, new in planned:
                question.difficulty = new
                db.flush()
                add_version(db, question, None, NOTE)
            db.commit()
            print(f"\n已写入 {len(planned)} 道难度并留版本快照")
        elif not args.apply:
            print("\n预览模式：未写库，确认后加 --apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
