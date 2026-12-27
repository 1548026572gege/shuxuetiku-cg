"""全文检索的中文分词与 FTS5 查询构造（纯标准库）。

SQLite 自带 unicode61 不会切中文，因此索引与查询都先转成「英文/数字词 + 中文二元组 + LaTeX 公式词元」，
用空格写入 FTS5。例如「裂项相消」→ `裂项 项相 相消`，查询时要求这些二元组同时命中。

公式符号从 `$...$` / `$$...$$` 片段里抽取：命令名去掉反斜杠并小写（`\\frac` → `frac`，
`\\sqrt` → `sqrt`，`\\triangle` → `triangle`），变量与数字连续串按英文词处理，`{}`、`^`、`_`、`&`、
`\\\\` 等排版符号直接忽略。这样用户输入 `\\frac`、`frac`、`sin` 都能命中同一批题目。
"""

from __future__ import annotations

import logging
import re

from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings

logger = logging.getLogger(__name__)

ASCII_WORD = re.compile(r"[A-Za-z0-9]+")
CJK_RUN = re.compile(r"[\u4e00-\u9fff]+")
# 公式片段：$...$ 或 $$...$$
MATH_SEGMENT = re.compile(r"\${1,2}([^$]+?)\${1,2}")
# LaTeX 命令名：一个或两个反斜杠 + 至少两个字母（\frac、\sqrt、\angle、\le、\times）
LATEX_COMMAND = re.compile(r"\\{1,2}([A-Za-z]{2,})")


def tokenize(text: str) -> list[str]:
    tokens = [word.lower() for word in ASCII_WORD.findall(text)]
    for run in CJK_RUN.findall(text):
        if len(run) == 1:
            tokens.append(run)
        else:
            tokens.extend(run[index : index + 2] for index in range(len(run) - 1))
    return tokens


def math_terms(text: str) -> list[str]:
    """从公式片段抽取可检索词元（LaTeX 命令名 + 变量/数字串），保持顺序并去重。"""
    terms: list[str] = []
    seen: set[str] = set()

    def add(token: str) -> None:
        token = token.lower()
        if token and token not in seen:
            seen.add(token)
            terms.append(token)

    for segment in MATH_SEGMENT.findall(text):
        for command in LATEX_COMMAND.findall(segment):
            add(command)
        for word in ASCII_WORD.findall(segment):
            add(word)
    return terms


def index_text(*parts: str | None) -> str:
    """把题目各字段转成可索引的 token 流。"""
    merged = " ".join(part for part in parts if part)
    tokens = tokenize(merged)
    # 追加公式词元；已在英文词里的命令名不重复写入，避免索引膨胀
    seen = set(tokens)
    for term in math_terms(merged):
        if term not in seen:
            seen.add(term)
            tokens.append(term)
    return " ".join(tokens)


def match_query(keyword: str) -> str | None:
    """构造 FTS5 MATCH 表达式；无法分词时返回 None（调用方回退 LIKE）。

    查询里的 LaTeX 命令（`\\frac`、`\\sin`）与不带反斜杠的普通英文（`frac`、`sin`）
    归一化成同一词元；每个词元用双引号包裹后做 AND 查询，避免 FTS5 语法字符触发报错。
    """
    tokens: list[str] = []
    seen: set[str] = set()

    def add(token: str) -> None:
        token = token.lower().replace('"', "")
        if token and token not in seen:
            seen.add(token)
            tokens.append(token)

    for token in tokenize(keyword):
        add(token)
    for command in LATEX_COMMAND.findall(keyword):
        add(command)
    if not tokens:
        return None
    # 全部 token 同时命中（AND），短语用双引号防止特殊字符
    return " ".join(f'"{token}"' for token in tokens)


def _fts5_ids(db: Session, keyword: str) -> list[int] | None:
    """SQLite FTS5 检索题目 id；索引不存在/不可用或无法分词时返回 None。"""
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


def search_question_ids(db: Session, keyword: str) -> list[int] | None:
    """检索题目 id；索引不存在/不可用时返回 None，由调用方回退 LIKE。

    后端由 `settings.search_backend` 决定：
    - `fts5`（默认）：SQLite FTS5 虚表 `question_fts`；
    - `opensearch`：OpenSearch/Elasticsearch，异常或未配置时返回 None（上层回退 LIKE）；
    - `auto`：OpenSearch 可用时优先，否则直接用 FTS5，服务中途不可用也回退 FTS5。
    """
    backend = (settings.search_backend or "fts5").strip().lower()
    if backend in {"opensearch", "auto"}:
        # 延迟导入：search_opensearch 反过来依赖本模块的 index_text，避免循环导入
        from app.services import search_opensearch

        if backend == "opensearch" or search_opensearch.available():
            ids = search_opensearch.search_ids(keyword)
            if ids is not None:
                return ids
            logger.warning("OpenSearch 检索不可用，回退：backend=%s keyword=%r", backend, keyword)
            if backend == "opensearch":
                return None
    return _fts5_ids(db, keyword)

