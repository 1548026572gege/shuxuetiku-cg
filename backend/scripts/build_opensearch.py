"""全量重建 OpenSearch / Elasticsearch 检索索引（可选后端）。

默认检索走 SQLite FTS5（`scripts/build_fts.py`），本脚本只在配置了 OpenSearch 时使用：

    # backend/.env 里配置后执行（索引不存在会自动创建）
    APP_SEARCH_BACKEND=auto
    APP_OPENSEARCH_URL=http://127.0.0.1:9200

    .venv/bin/python scripts/build_opensearch.py             # 覆盖写入
    .venv/bin/python scripts/build_opensearch.py --recreate  # 删除并重建索引后全量灌库

未配置 `APP_OPENSEARCH_URL` 时直接跳过并以退出码 0 结束，不影响日常使用。
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import selectinload  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.core.config import settings  # noqa: E402
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question  # noqa: E402
from app.services import search_opensearch  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="重建 OpenSearch 检索索引")
    parser.add_argument("--recreate", action="store_true", help="先删除索引再重建")
    args = parser.parse_args()

    if not settings.opensearch_url:
        print("未配置 APP_OPENSEARCH_URL，跳过")
        return 0

    if not search_opensearch.available():
        print(f"OpenSearch 服务不可用：{settings.opensearch_url}（检查地址与集群状态）")
        return 1

    started = time.time()
    if args.recreate:
        if not search_opensearch.recreate_index():
            print(f"索引重建失败：{settings.opensearch_index}")
            return 1
        print(f"已重建索引 {settings.opensearch_index}")
    elif not search_opensearch.ensure_index():
        print(f"索引创建失败：{settings.opensearch_index}")
        return 1

    with SessionLocal() as db:
        questions = db.execute(
            select(Question).options(
                selectinload(Question.primary_kp), selectinload(Question.tags)
            )
        ).scalars().all()
        rows = [search_opensearch.build_document(question) for question in questions]

    def progress(batch: int, indexed: int) -> None:
        print(f"批次 {batch}：已提交 {indexed} 条")

    try:
        result = search_opensearch.bulk_index(rows, on_batch=progress)
    except RuntimeError as exc:
        print(f"写入失败：{exc}")
        return 1

    print(
        f"索引完成：{result['indexed']} 道题，{result['batches']} 批，"
        f"用时 {time.time() - started:.1f}s"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
