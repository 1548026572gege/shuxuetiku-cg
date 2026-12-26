"""全文检索的中文分词与 FTS5 查询构造（纯标准库）。

SQLite 自带 unicode61 不会切中文，因此索引与查询都先转成「英文/数字词 + 中文二元组」，
用空格写入 FTS5。例如「裂项相消」→ `裂项 项相 相消`，查询时要求这些二元组同时命中。
"""

from __future__ import annotations

import re

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

ASCII_WORD = re.compile(r"[A-Za-z0-9]+")
CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text: str) -> list[str]:
    tokens = [word.lower() for word in ASCII_WORD.findall(text)]
    for run in CJK_RUN.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tokens


def index_text(*parts: str | None) -> str:
    """把题目各字段转成可索引的 token 流。"""
    return " ".join(tokenize(" ".join(part for part in parts if part)))


def match_query(keyword: str) -> str | None:
    """构造 FTS5 MATCH 表达式；无法分词时返回 None（调用方回退 LIKE）。"""
    tokens = tokenize(keyword)
    if not tokens:
        return None
    # 全部 token 同时命中（AND），短语用双引号防止特殊字符
    return " ".join(f'"{token}"' for token in tokens)


def search_question_ids(db: Session, keyword: str) -> list[int] | None:
    """用 FTS5 检索题目 id；索引不存在/不可用时返回 None，由调用方回退 LIKE。"""
    query = match_query(keyword)
    if query is None:
        return None
    try:
        rows = db.execute(
            text("SELECT question_id FROM question_fts WHERE question_fts MATCH :query"),
            {"query": query},
        ).all()
    except SQLAlchemyError:
        return None
    return [row[0] for row in rows]
