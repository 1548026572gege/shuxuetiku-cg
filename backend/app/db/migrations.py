"""轻量数据库迁移：为已存在的 SQLite 库补充新增列（幂等）。

`Base.metadata.create_all` 只能建新表，不能给老表加列；这里集中登记手工 ALTER。
"""

from sqlalchemy import inspect, text

from app.core.security import hash_password
from app.db.base import engine

# 演示账号的初始密码（仅本地演示用，公网部署请注册真实账号并弃用 demo）
DEMO_PASSWORD = "demo123456"


def run_migrations() -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    if "user" not in tables:
        return

    columns = {column["name"] for column in inspector.get_columns("user")}
    with engine.begin() as conn:
        if "password_hash" not in columns:
            conn.execute(text("ALTER TABLE user ADD COLUMN password_hash VARCHAR(128)"))

        needs_demo_password = conn.execute(
            text("SELECT 1 FROM user WHERE username = 'demo' AND password_hash IS NULL")
        ).first()
        if needs_demo_password:
            conn.execute(
                text("UPDATE user SET password_hash = :password_hash WHERE username = 'demo'"),
                {"password_hash": hash_password(DEMO_PASSWORD)},
            )
