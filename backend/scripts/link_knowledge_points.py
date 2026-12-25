"""重建知识体系并给真题挂考点。

用法：
    python scripts/link_knowledge_points.py               # 重建知识树 + 全量挂考点
    python scripts/link_knowledge_points.py --keep-tree   # 只挂考点，不动知识树

匹配规则：用 knowledge_tree.KP_KEYWORDS 里的正则扫描题干/选项/解析，
按命中次数打分（题干权重更高），取分值最高的考点作为主考点，
其余达到阈值的考点作为附加考点写入 question_kp。
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete, insert, select, update  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.db.knowledge_tree import KP_KEYWORDS  # noqa: E402
from app.db.seed import _create_knowledge  # noqa: E402
from app.models.associations import question_kp  # noqa: E402
from app.models.knowledge import KnowledgePoint  # noqa: E402
from app.models.question import Question  # noqa: E402

STEM_WEIGHT = 3
OPTION_WEIGHT = 2
ANALYSIS_WEIGHT = 1
MIN_SCORE = 3
MAX_LINKS = 3


def rebuild_tree(db) -> dict[str, KnowledgePoint]:
    db.execute(delete(question_kp))
    db.execute(update(Question).values(primary_kp_id=None))
    db.execute(delete(KnowledgePoint))
    db.commit()
    kp_map = _create_knowledge(db)
    db.commit()
    print(f"知识树已重建：{len(kp_map)} 个节点")
    return kp_map


def build_matchers(kp_map: dict[str, KnowledgePoint]):
    matchers = []
    dropped = 0
    for name, pattern in KP_KEYWORDS.items():
        node = kp_map.get(name)
        if node is None:
            continue
        # 单字关键词（模、图、体等）区分度太低，会命中几乎每道题，直接丢弃
        if "\\|" not in pattern:
            kept = [alt for alt in pattern.split("|") if len(alt) >= 2]
            if kept:
                dropped += len(pattern.split("|")) - len(kept)
                pattern = "|".join(kept)
        matcher = re.compile(pattern)
        # 能匹配空串的规则没有区分度，直接跳过
        if matcher.match(""):
            dropped += 1
            continue
        # 以关键词字符数作为“具体度”，命中同样多时优先具体考点
        weight = min(len(name), 12)
        matchers.append((node.id, matcher, weight, name))
    print(f"编译 {len(matchers)} 条考点规则，剔除 {dropped} 条单字关键词")
    return matchers


def score_question(question: Question, matchers) -> list[tuple[int, int, str]]:
    options = question.options
    if isinstance(options, list):
        options = " ".join(str(item) for item in options)
    parts = [
        (question.stem or "", STEM_WEIGHT),
        (options or "", OPTION_WEIGHT),
        (question.analysis or "", ANALYSIS_WEIGHT),
    ]
    hits: defaultdict[int, list] = defaultdict(lambda: [0, ""])
    for point_id, matcher, weight, name in matchers:
        total = 0
        for text, w in parts:
            if not text:
                continue
            found = matcher.findall(text)
            if found:
                # 单个规则重复命中不叠加，避免高频宽泛词压过具体考点
                total += min(len(found), 3) * w
        if total:
            hits[point_id][0] = total + weight
            hits[point_id][1] = name
    return [(pid, s, n) for pid, (s, n) in hits.items()]


def main() -> int:
    parser = argparse.ArgumentParser(description="重建知识体系并给题目挂考点")
    parser.add_argument("--keep-tree", action="store_true", help="保留现有知识树，只重新挂考点")
    parser.add_argument("--limit", type=int, default=0, help="只处理前 N 道（调试用）")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        if args.keep_tree:
            kp_map = {
                node.name: node for node in db.scalars(select(KnowledgePoint)).all()
            }
        else:
            kp_map = rebuild_tree(db)

        matchers = build_matchers(kp_map)
        print(f"可用考点 {len(matchers)} 个，开始扫描题目")

        stmt = select(Question).where(Question.origin == "真题").order_by(Question.id)
        if args.limit:
            stmt = stmt.limit(args.limit)
        questions = db.scalars(stmt).all()

        db.execute(delete(question_kp))
        db.commit()

        linked = 0
        links: list[dict] = []
        for index, question in enumerate(questions, start=1):
            ranked = score_question(question, matchers)
            ranked = [item for item in ranked if item[1] >= MIN_SCORE]
            ranked.sort(key=lambda item: (-item[1], -len(item[2])))
            ranked = ranked[:MAX_LINKS]
            if not ranked:
                continue
            linked += 1
            question.primary_kp_id = ranked[0][0]
            for point_id, _score, _name in ranked:
                links.append({"question_id": question.id, "knowledge_point_id": point_id})
            if len(links) >= 500:
                db.execute(insert(question_kp), links)
                db.commit()
                links.clear()
            if index % 2000 == 0:
                print(f"  已处理 {index}/{len(questions)}，命中 {linked} 道")
        if links:
            db.execute(insert(question_kp), links)
        db.commit()

        print(f"完成：题目 {len(questions)} 道，挂上考点 {linked} 道（{linked / max(1, len(questions)):.1%}）")

    with SessionLocal() as db:
        from sqlalchemy import func

        rows = db.execute(
            select(KnowledgePoint.name, func.count(question_kp.c.question_id))
            .join(question_kp, question_kp.c.knowledge_point_id == KnowledgePoint.id)
            .group_by(KnowledgePoint.id)
            .order_by(func.count(question_kp.c.question_id).desc())
            .limit(10)
        ).all()
        print("题量最多的考点：")
        for name, count in rows:
            print(f"  {name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
