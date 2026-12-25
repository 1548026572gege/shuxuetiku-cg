"""用向量相似度给题目匹配考点（纯 Python TF-IDF，无第三方依赖）。

思路：把「考点」表示成一篇文档（考点名 + 章节名 + 关键词表 + 模块名），
把每道题表示成一篇文档（题干 + 选项 + 解析），用中文二元字符组 + 英文词
做 TF-IDF，再算余弦相似度取 Top-K。

用法：
    python scripts/vector_link_kp.py            # 只评估，不写库
    python scripts/vector_link_kp.py --apply    # 写入 question_kp 与 primary_kp_id
    python scripts/vector_link_kp.py --apply --topk 1 --threshold 0.12
"""

from __future__ import annotations

import argparse
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete, insert, select, update  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.db.knowledge_tree import KP_KEYWORDS, SYNONYMS, TREE  # noqa: E402
from app.models.associations import question_kp  # noqa: E402
from app.models.knowledge import KnowledgePoint  # noqa: E402
from app.models.question import Question  # noqa: E402

LATEX_CMD = re.compile(r"\\[A-Za-z]+")
NON_WORD = re.compile(r"[^0-9A-Za-z\u4e00-\u9fff]+")
CJK_CHAR = re.compile(r"[\u4e00-\u9fff]")
ASCII_WORD = re.compile(r"[a-z]{2,}")

# 数学命令本身就是强主题信号，转成单词保留，而不是直接丢弃
CMD_WORDS = {
    "sin": "sin", "cos": "cos", "tan": "tan", "cot": "cot", "sec": "sec", "csc": "csc",
    "arcsin": "arcsin", "arccos": "arccos", "arctan": "arctan",
    "log": "log", "ln": "ln", "lg": "lg", "lim": "lim", "sum": "sum", "prod": "prod",
    "int": "int", "iint": "int2", "oint": "oint", "frac": "frac", "dfrac": "frac",
    "sqrt": "sqrt", "vec": "vec", "overrightarrow": "vec", "overline": "overline",
    "pi": "pi", "theta": "theta", "alpha": "alpha", "beta": "beta", "omega": "omega",
    "varphi": "phi", "varphi2": "phi", "infty": "inf", "le": "le", "ge": "ge",
    "leqslant": "le", "geqslant": "ge", "pm": "pm", "cdot": "cdot", "times": "times",
    "perp": "perp", "parallel": "parallel", "angle": "angle", "triangle": "triangle",
    "begin": " ", "end": " ", "left": " ", "right": " ", "mathrm": " ", "text": " ",
}


def _command_word(match: re.Match) -> str:
    name = match.group(0)[1:]
    return f" {CMD_WORDS.get(name, ' ')} "


def clean_text(text: str) -> str:
    text = LATEX_CMD.sub(_command_word, text or "")
    text = NON_WORD.sub(" ", text)
    return text.lower()


def tokenize(text: str) -> list[str]:
    """中文取二元字符组并补单字，英文/数学命令取长度 ≥2 的词。"""
    text = clean_text(text)
    cjk = "".join(CJK_CHAR.findall(text))
    tokens: list[str] = []
    if len(cjk) >= 2:
        tokens.extend(cjk[i : i + 2] for i in range(len(cjk) - 1))
    tokens.extend(cjk)
    tokens.extend(ASCII_WORD.findall(text))
    return tokens


def build_kp_documents() -> dict[str, str]:
    """考点 → 文档文本。关键词表里的正则写法先还原成普通词。"""
    docs: dict[str, str] = {}
    for module_name, chapters in TREE:
        for chapter_name, _trend, points in chapters:
            for (point_name, *_rest) in points:
                keywords = SYNONYMS.get(point_name, "")
                plain = re.sub(r"[|()?*+\[\]\\\\{}.^$]", " ", keywords)
                docs[point_name] = f"{module_name} {chapter_name} {point_name} {plain}"
    return docs


def tfidf_vector(tokens: list[str], idf: dict[str, float]) -> dict[str, float]:
    counter = Counter(tokens)
    if not counter:
        return {}
    vector = {
        term: (1.0 + math.log(count)) * idf.get(term, 0.0)
        for term, count in counter.items()
        if idf.get(term, 0.0) > 0
    }
    norm = math.sqrt(sum(value * value for value in vector.values())) or 1.0
    return {term: value / norm for term, value in vector.items()}


def keyword_scores(question, matchers) -> list[tuple[int, float]]:
    """关键词打分，作为向量相似度不足时的兜底。"""
    options = question.options
    if isinstance(options, list):
        options = " ".join(str(item) for item in options)
    parts = [(question.stem or "", 3), (options or "", 2), (question.analysis or "", 1)]
    hits: dict[int, float] = {}
    for point_id, matcher, weight in matchers:
        total = 0
        for text, w in parts:
            if not text:
                continue
            found = matcher.findall(text)
            if found:
                total += min(len(found), 3) * w
        if total:
            hits[point_id] = total + weight
    return sorted(hits.items(), key=lambda item: -item[1])


def main() -> int:
    parser = argparse.ArgumentParser(description="向量相似度为题目匹配考点")
    parser.add_argument("--topk", type=int, default=3)
    parser.add_argument("--threshold", type=float, default=0.10, help="最低余弦相似度")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--show", type=int, default=0, help="打印前 N 道题的预测结果")
    parser.add_argument(
        "--kp-df-max", type=int, default=8, help="某词出现在超过 N 个考点文档中即视为泛词剔除"
    )
    parser.add_argument(
        "--keyword-fallback",
        action="store_true",
        help="向量相似度不足时退回关键词规则，保证覆盖率",
    )
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        nodes = db.scalars(select(KnowledgePoint)).all()
        id_by_name = {node.name: node.id for node in nodes}

        kp_docs = build_kp_documents()
        kp_items = [
            (id_by_name[name], text) for name, text in kp_docs.items() if name in id_by_name
        ]
        print(f"考点文档 {len(kp_items)} 篇")

        stmt = select(Question).order_by(Question.id)
        if args.limit:
            stmt = stmt.limit(args.limit)
        questions = db.scalars(stmt).all()
        print(f"题目 {len(questions)} 道")

        # 语料：题目正文 + 考点文档一起统计 idf，避免考点侧词被系统性放大
        corpus_tokens: list[list[str]] = []
        for question in questions:
            options = question.options
            if isinstance(options, list):
                options = " ".join(str(item) for item in options)
            corpus_tokens.append(
                tokenize(f"{question.stem or ''} {options or ''} {question.analysis or ''}")
            )
        kp_tokens = [tokenize(text) for _pid, text in kp_items]
        corpus_tokens.extend(kp_tokens)

        df: Counter = Counter()
        for tokens in corpus_tokens:
            df.update(set(tokens))
        total_docs = len(corpus_tokens)
        idf = {term: math.log((1 + total_docs) / (1 + count)) + 1.0 for term, count in df.items()}

        # 考点侧：向量 + 倒排索引（term → [(考点下标, 权重)]）
        # 只保留「能区分考点」的词：在过多考点文档里都出现的词（面积、最值、数列…）
        # 起不到区分作用，反而让兄弟考点互相串味，这里直接剔除。
        kp_df: Counter = Counter()
        for tokens in kp_tokens:
            kp_df.update(set(tokens))
        postings: dict[str, list[tuple[int, float]]] = defaultdict(list)
        kept_terms = 0
        for index, tokens in enumerate(kp_tokens):
            for term, weight in tfidf_vector(tokens, idf).items():
                if kp_df.get(term, 0) > args.kp_df_max:
                    continue
                postings[term].append((index, weight))
                kept_terms += 1
        print(f"考点侧保留 {len(postings)} 个区分性词（剔除 {len(kp_df) - len(postings)} 个泛词）")

        kp_ids = [pid for pid, _text in kp_items]
        kp_names = [name for name, _text in kp_docs.items() if name in id_by_name]
        id_to_name = {node.id: node.name for node in nodes}

        matchers = []
        if args.keyword_fallback:
            for name, pattern in KP_KEYWORDS.items():
                node_id = id_by_name.get(name)
                if not node_id:
                    continue
                try:
                    matcher = re.compile(pattern)
                except re.error:
                    continue
                if matcher.match(""):
                    continue
                matchers.append((node_id, matcher, min(len(name), 12)))

        # 基线：现有关键词挂载结果，用于对比一致率
        baseline: dict[int, int] = {}
        rows = db.execute(
            select(Question.id, Question.primary_kp_id).where(Question.primary_kp_id.is_not(None))
        ).all()
        baseline = {qid: pid for qid, pid in rows}
        if args.apply:
            db.execute(delete(question_kp))
            db.execute(update(Question).values(primary_kp_id=None))
            db.commit()

        links: list[dict] = []
        primary_updates: list[dict] = []
        same = 0
        compared = 0
        matched = 0
        fallback_count = 0
        scores_all: list[float] = []
        debug: list[tuple] = []

        for question, tokens in zip(questions, corpus_tokens[: len(questions)]):
            vector = tfidf_vector(tokens, idf)
            accumulator: defaultdict[int, float] = defaultdict(float)
            for term, q_weight in vector.items():
                for kp_index, kp_weight in postings.get(term, ()):
                    accumulator[kp_index] += q_weight * kp_weight
            if not accumulator:
                continue
            ranked = sorted(accumulator.items(), key=lambda item: -item[1])[: args.topk]
            ranked = [(idx, score) for idx, score in ranked if score >= args.threshold]
            picked = [(kp_ids[idx], score) for idx, score in ranked]
            source = "向量"
            if not picked and matchers:
                kw = [(pid, s) for pid, s in keyword_scores(question, matchers) if s >= 3]
                picked = kw[: args.topk]
                source = "关键词"
                if picked:
                    fallback_count += 1
            if not picked:
                continue
            matched += 1
            if source == "向量":
                scores_all.append(picked[0][1])
            best_id = picked[0][0]
            if question.id in baseline:
                compared += 1
                if baseline[question.id] == best_id:
                    same += 1
            for pid, _score in picked:
                links.append({"question_id": question.id, "knowledge_point_id": pid})
            primary_updates.append({"qid": question.id, "pid": best_id})
            if len(debug) < args.show:
                debug.append(
                    (
                        question.code,
                        f"{source}:{id_to_name.get(best_id, '?')}",
                        picked[0][1],
                        id_to_name.get(baseline.get(question.id, -1), "-"),
                        (question.stem or "")[:46].replace("\n", " "),
                    )
                )
            if len(links) >= 2000:
                if args.apply:
                    db.execute(insert(question_kp), links)
                    db.commit()
                links.clear()

        avg_top = sum(scores_all) / len(scores_all) if scores_all else 0.0
        print(
            f"命中 {matched}/{len(questions)}（{matched / max(1, len(questions)):.1%}），"
            f"其中关键词兜底 {fallback_count} 道，向量平均最高相似度 {avg_top:.3f}"
        )
        if compared:
            print(f"与关键词法主考点一致率 {same / compared:.1%}（对比 {compared} 道）")
        for code, pred, score, base, stem in debug:
            print(f"  {code} | 向量={pred}({score:.3f}) | 关键词={base} | {stem}")

        if not args.apply:
            print("未加 --apply，结果未写库")
            return 0

        if links:
            db.execute(insert(question_kp), links)
            db.commit()
        if primary_updates:
            db.bulk_update_mappings(
                Question,
                [
                    {"id": item["qid"], "primary_kp_id": item["pid"]}
                    for item in primary_updates
                ],
            )
            db.commit()
        print(f"已写入 question_kp（{len(primary_updates)} 道题设置主考点）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
