"""OpenSearch / Elasticsearch 可选检索后端（纯标准库，不新增依赖）。

默认检索仍走 SQLite FTS5（见 `text_search.py`），本模块只在配置了 `APP_OPENSEARCH_URL`
且 `APP_SEARCH_BACKEND` 为 `opensearch` / `auto` 时参与检索：

- 索引文档里的 `tokens` 字段直接复用 `text_search.index_text` 的输出（中文二元组 +
  英文/数字词 + LaTeX 命令词元），因此中英文与公式符号的切分口径与 FTS5 完全一致；
- `stem`/`options_text`/`answer`/`analysis`/`kp_names`/`tags` 用内置 `standard` 分析器，
  不依赖 `ik` 等分词插件；
- 任何网络异常都由调用方处理：`search_ids` 返回 None，上层回退 FTS5 / LIKE。

HTTP 交互全部走 `urllib.request`，避免为可选功能引入 Python 依赖。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from typing import Any

from app.core.config import settings
from app.services.text_search import index_text

# 单批提交条数：500 条一批，兼顾请求体大小与进度可见性
BATCH_SIZE = 500
# 检索返回上限：上层仍要按筛选条件与分页收口，这里只保证召回足够
SEARCH_SIZE = 2000


def _base_url() -> str:
    return settings.opensearch_url.rstrip("/")


def _loads(raw: bytes | None) -> Any:
    if not raw:
        return None
    try:
        return json.loads(raw.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        return None


def _request(
    method: str,
    path: str,
    payload: Any = None,
    *,
    timeout: float | None = None,
) -> tuple[int, Any]:
    """发一次 HTTP 请求，返回 (状态码, 解析后的 JSON)；HTTPError 也按状态码返回。"""
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        f"{_base_url()}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout or settings.opensearch_timeout) as response:
            status = getattr(response, "status", 200)
            return int(status), _loads(response.read())
    except urllib.error.HTTPError as exc:
        return int(exc.code), _loads(exc.read())


# 文本字段统一用内置 standard 分析器（不依赖 ik 等插件）
TEXT_FIELD: dict[str, str] = {"type": "text", "analyzer": "standard"}


def _mappings() -> dict[str, Any]:
    def text_field() -> dict[str, str]:
        return dict(TEXT_FIELD)

    return {
        "properties": {
            "stem": text_field(),
            "options_text": text_field(),
            "answer": text_field(),
            "analysis": text_field(),
            "kp_names": text_field(),
            "tags": text_field(),
            # 预处理后的 token 流（中文二元组 + 公式词元），权重最高
            "tokens": text_field(),
            "code": {"type": "keyword"},
            "year": {"type": "integer"},
            "question_type": {"type": "integer"},
            "difficulty": {"type": "integer"},
            "stage": {"type": "keyword"},
        }
    }


def available() -> bool:
    """集群健康检查：未配置地址、请求失败或状态为 red 时视为不可用。"""
    if not settings.opensearch_url:
        return False
    try:
        status, body = _request("GET", "/_cluster/health", timeout=2.0)
    except (urllib.error.URLError, OSError, ValueError):
        return False
    if status != 200 or not isinstance(body, dict):
        return False
    return body.get("status") in {"green", "yellow"}


def ensure_index() -> bool:
    """按 mappings 创建索引；索引已存在视为成功。"""
    status, body = _request("PUT", f"/{settings.opensearch_index}", {"mappings": _mappings()})
    if status in (200, 201):
        return True
    if isinstance(body, dict):
        error = body.get("error")
        if isinstance(error, dict) and error.get("type") == "resource_already_exists_exception":
            return True
        if body.get("acknowledged"):
            return True
    return False


def recreate_index() -> bool:
    """删除索引（不存在则忽略）后按 mappings 重建。"""
    _request("DELETE", f"/{settings.opensearch_index}")
    return ensure_index()


def build_document(question: Any) -> dict:
    """把题目 ORM 对象转成索引文档；分词口径与 `scripts/build_fts.py` 保持一致。"""
    kp_names = question.primary_kp.name if question.primary_kp else ""
    tags = " ".join(tag.name for tag in question.tags)
    options_text = str(question.options or "")
    return {
        "id": question.id,
        "stem": question.stem or "",
        "options_text": options_text,
        "answer": question.answer or "",
        "analysis": question.analysis or "",
        "kp_names": kp_names,
        "tags": tags,
        "tokens": index_text(
            question.code,
            question.stem,
            options_text,
            question.answer,
            question.analysis,
            kp_names or None,
            tags or None,
        ),
        "code": question.code,
        "year": question.year,
        "question_type": question.question_type,
        "difficulty": question.difficulty,
        "stage": question.stage,
    }


def bulk_index(
    rows: Iterable[dict],
    *,
    on_batch: Callable[[int, int], None] | None = None,
) -> dict:
    """批量写入索引（每批 BATCH_SIZE 条），返回 {indexed, batches}。

    `rows` 为 `build_document` 生成的文档；缺 `tokens` 时按同口径补算。
    """
    if not settings.opensearch_url:
        raise RuntimeError("未配置 APP_OPENSEARCH_URL")
    batch: list[dict] = []
    indexed = 0
    batches = 0

    def flush() -> None:
        nonlocal indexed, batches
        lines: list[str] = []
        for row in batch:
            doc = {key: value for key, value in row.items() if key != "id"}
            doc.setdefault("tokens", index_text(row.get("stem"), row.get("answer")))
            lines.append(json.dumps({"index": {"_index": settings.opensearch_index, "_id": row["id"]}}))
            lines.append(json.dumps(doc, ensure_ascii=False))
        body = ("\n".join(lines) + "\n").encode("utf-8")
        request = urllib.request.Request(
            f"{_base_url()}/{settings.opensearch_index}/_bulk?refresh=true",
            data=body,
            headers={"Content-Type": "application/x-ndjson"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=settings.opensearch_timeout) as response:
                result = _loads(response.read())
        except urllib.error.HTTPError as exc:
            raise RuntimeError(f"批量写入失败：HTTP {exc.code}") from exc
        except (urllib.error.URLError, OSError, ValueError) as exc:
            raise RuntimeError(f"批量写入失败：{exc}") from exc
        if isinstance(result, dict) and result.get("errors"):
            raise RuntimeError("批量写入存在失败文档，请检查索引 mappings 与数据")
        indexed += len(batch)
        batches += 1
        if on_batch is not None:
            on_batch(batches, indexed)
        batch.clear()

    for row in rows:
        batch.append(row)
        if len(batch) >= BATCH_SIZE:
            flush()
    if batch:
        flush()
    return {"indexed": indexed, "batches": batches}


def search_ids(keyword: str, size: int = SEARCH_SIZE) -> list[int] | None:
    """用 `_search` 检索题目 id；未配置或请求异常时返回 None（调用方回退）。"""
    if not settings.opensearch_url:
        return None
    should: list[dict] = [
        {
            "multi_match": {
                "query": keyword,
                "fields": ["tokens^3", "stem^2", "answer", "analysis", "code"],
            }
        }
    ]
    tokens = index_text(keyword)
    if tokens:
        # 兜底查询：预处理后的词元要求全部命中，与 FTS5 的 AND 语义对齐
        should.append({"match": {"tokens": {"query": tokens, "operator": "and"}}})
    payload = {
        "size": size,
        "_source": False,
        "query": {"bool": {"should": should, "minimum_should_match": 1}},
    }
    try:
        status, body = _request("POST", f"/{settings.opensearch_index}/_search", payload)
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if status != 200 or not isinstance(body, dict):
        return None
    hits = body.get("hits")
    if not isinstance(hits, dict):
        return None
    try:
        return [int(hit["_id"]) for hit in hits.get("hits") or []]
    except (KeyError, TypeError, ValueError):
        return None


def doc_count() -> int | None:
    """索引内文档数；索引不存在或请求失败返回 None。"""
    if not settings.opensearch_url:
        return None
    try:
        status, body = _request("GET", f"/{settings.opensearch_index}/_count", timeout=2.0)
    except (urllib.error.URLError, OSError, ValueError):
        return None
    if status != 200 or not isinstance(body, dict):
        return None
    count = body.get("count")
    return int(count) if isinstance(count, int) else None


def health() -> dict:
    """诊断信息：{enabled, available, url, index, doc_count?}，供 `/api/search/health` 使用。"""
    info: dict[str, Any] = {
        "enabled": bool(settings.opensearch_url),
        "available": False,
        "url": settings.opensearch_url,
        "index": settings.opensearch_index,
    }
    if not info["enabled"]:
        return info
    info["available"] = available()
    if info["available"]:
        count = doc_count()
        if count is not None:
            info["doc_count"] = count
    return info
