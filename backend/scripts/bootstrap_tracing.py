"""按历史作答重建全部用户的知识追踪状态与快照（幂等）。

先按 `created_at` 顺序重放练习/复习/整卷的已判分作答，得到每个 level3 考点的掌握概率；
重复执行不会累加（重建前会先清空该用户的 `knowledge_state` 与 `knowledge_snapshot`）。

用法：python scripts/bootstrap_tracing.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.models.learning import User  # noqa: E402
from app.services.tracing import bootstrap  # noqa: E402


def main() -> int:
    # 单独跑脚本时两表可能还没建（服务未重启过）
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        users = db.execute(select(User).order_by(User.id)).scalars().all()
        for user in users:
            counts = bootstrap(db, user.id)
            db.commit()
            print(
                f"{user.username}（id={user.id}）：考点 {counts['states']} 个，"
                f"快照 {counts['snapshots']} 条"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
