"""轻量数据库迁移：为已存在的 SQLite 库补充新增列（幂等）。

`Base.metadata.create_all` 只能建新表，不能给老表加列；这里集中登记手工 ALTER。
"""

from sqlalchemy import inspect, text

from app.core.security import hash_password
from app.db.base import engine

# 演示账号的初始密码（仅本地演示用，公网部署请注册真实账号并弃用 demo）
DEMO_PASSWORD = "demo123456"


def _rebuild_user_answer(conn, old_columns: set[str]) -> None:
    """重建 user_answer 表：放开 is_correct 的 NOT NULL 并补 paper_record_id。

    SQLite 不能修改列约束，只能新建表 → 拷数据 → 换名，索引按最终结构重建。
    """
    conn.execute(
        text(
            """
            CREATE TABLE user_answer_new (
                id INTEGER NOT NULL,
                user_id INTEGER NOT NULL,
                question_id INTEGER NOT NULL,
                answer TEXT,
                is_correct BOOLEAN,
                duration INTEGER,
                mode VARCHAR(16) NOT NULL,
                paper_record_id INTEGER REFERENCES paper_record(id) ON DELETE CASCADE,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                score REAL,
                comment TEXT,
                grader_id INTEGER REFERENCES user(id) ON DELETE SET NULL,
                reviewed_at DATETIME,
                image_urls JSON DEFAULT '[]',
                PRIMARY KEY (id),
                FOREIGN KEY(user_id) REFERENCES user (id) ON DELETE CASCADE,
                FOREIGN KEY(question_id) REFERENCES question (id) ON DELETE CASCADE
            )
            """
        )
    )
    shared = ", ".join(
        name
        for name in (
            "id",
            "user_id",
            "question_id",
            "answer",
            "is_correct",
            "duration",
            "mode",
            "paper_record_id",
            "created_at",
            "score",
            "comment",
            "grader_id",
            "reviewed_at",
            "image_urls",
        )
        if name in old_columns
    )
    conn.execute(
        text(f"INSERT INTO user_answer_new ({shared}) SELECT {shared} FROM user_answer")
    )
    conn.execute(text("DROP TABLE user_answer"))
    conn.execute(text("ALTER TABLE user_answer_new RENAME TO user_answer"))
    for ddl in (
        "CREATE INDEX ix_user_answer_user_id ON user_answer (user_id)",
        "CREATE INDEX ix_user_answer_question_id ON user_answer (question_id)",
        "CREATE INDEX ix_user_answer_is_correct ON user_answer (is_correct)",
        "CREATE INDEX ix_user_answer_paper_record_id ON user_answer (paper_record_id)",
    ):
        conn.execute(text(ddl))


def _rebuild_assignment(conn, old_columns: set[str]) -> None:
    """重建 assignment 表：放开 paper_id 的 NOT NULL 并补 kind/real_year/real_paper。

    真题卷作业不关联自建试卷，paper_id 需可空；存量作业按默认值归为 custom。
    """
    conn.execute(
        text(
            """
            CREATE TABLE assignment_new (
                id INTEGER NOT NULL,
                class_id INTEGER NOT NULL,
                paper_id INTEGER,
                title VARCHAR(128) NOT NULL,
                kind VARCHAR(16) NOT NULL DEFAULT 'custom',
                real_year INTEGER,
                real_paper VARCHAR(64),
                due_at DATETIME,
                created_by INTEGER,
                created_at DATETIME DEFAULT CURRENT_TIMESTAMP NOT NULL,
                PRIMARY KEY (id),
                FOREIGN KEY(class_id) REFERENCES class_group (id) ON DELETE CASCADE,
                FOREIGN KEY(paper_id) REFERENCES paper (id) ON DELETE CASCADE,
                FOREIGN KEY(created_by) REFERENCES user (id) ON DELETE SET NULL
            )
            """
        )
    )
    shared = ", ".join(
        name
        for name in (
            "id",
            "class_id",
            "paper_id",
            "title",
            "kind",
            "real_year",
            "real_paper",
            "due_at",
            "created_by",
            "created_at",
        )
        if name in old_columns
    )
    conn.execute(text(f"INSERT INTO assignment_new ({shared}) SELECT {shared} FROM assignment"))
    conn.execute(text("DROP TABLE assignment"))
    conn.execute(text("ALTER TABLE assignment_new RENAME TO assignment"))
    conn.execute(text("CREATE INDEX ix_assignment_class_id ON assignment (class_id)"))


def run_migrations() -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())

    with engine.begin() as conn:
        if "user" in tables:
            columns = {column["name"] for column in inspector.get_columns("user")}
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

        if "user_answer" in tables:
            info = {column["name"]: column for column in inspector.get_columns("user_answer")}
            columns = set(info)
            # 解答题待人工批改时 is_correct 存 NULL：老库的 NOT NULL 约束需重建表放开，
            # 重建后的表结构已是最终形态（含 paper_record_id）
            if not info["is_correct"]["nullable"]:
                _rebuild_user_answer(conn, columns)
                columns.add("paper_record_id")
            # 教师人工批改：得分、评语、批改人与批改时间
            if "score" not in columns:
                conn.execute(text("ALTER TABLE user_answer ADD COLUMN score REAL"))
            if "comment" not in columns:
                conn.execute(text("ALTER TABLE user_answer ADD COLUMN comment TEXT"))
            if "grader_id" not in columns:
                conn.execute(
                    text(
                        "ALTER TABLE user_answer ADD COLUMN grader_id INTEGER "
                        "REFERENCES user(id) ON DELETE SET NULL"
                    )
                )
            if "reviewed_at" not in columns:
                conn.execute(text("ALTER TABLE user_answer ADD COLUMN reviewed_at DATETIME"))
            # 解答题作答图片：前端压缩后的图片 URL 列表（默认空数组）
            if "image_urls" not in columns:
                conn.execute(
                    text("ALTER TABLE user_answer ADD COLUMN image_urls JSON DEFAULT '[]'")
                )
            # 整卷作答关联成绩记录：整卷提交的每题作答都能回溯到 paper_record
            if "paper_record_id" not in columns:
                conn.execute(
                    text(
                        "ALTER TABLE user_answer ADD COLUMN paper_record_id INTEGER "
                        "REFERENCES paper_record(id) ON DELETE CASCADE"
                    )
                )
                conn.execute(
                    text(
                        "CREATE INDEX ix_user_answer_paper_record_id "
                        "ON user_answer (paper_record_id)"
                    )
                )

        if "assignment" in tables:
            info = {column["name"]: column for column in inspector.get_columns("assignment")}
            columns = set(info)
            # 真题卷作业不关联自建试卷：paper_id 需可空，重建后的表结构已含 kind/real_year/real_paper
            if not info["paper_id"]["nullable"]:
                _rebuild_assignment(conn, columns)
                columns |= {"kind", "real_year", "real_paper"}
            # 作业类型：custom 自建试卷 / real 真题卷
            if "kind" not in columns:
                conn.execute(
                    text("ALTER TABLE assignment ADD COLUMN kind VARCHAR(16) NOT NULL DEFAULT 'custom'")
                )
            if "real_year" not in columns:
                conn.execute(text("ALTER TABLE assignment ADD COLUMN real_year INTEGER"))
            if "real_paper" not in columns:
                conn.execute(text("ALTER TABLE assignment ADD COLUMN real_paper VARCHAR(64)"))

        if "question" in tables:
            columns = {column["name"] for column in inspector.get_columns("question")}
            if "geometry" not in columns:
                conn.execute(text("ALTER TABLE question ADD COLUMN geometry JSON"))
            # 三维几何图形（Three.js 数据规范，见 docs/部署文档 8.10）
            if "geometry3d" not in columns:
                conn.execute(text("ALTER TABLE question ADD COLUMN geometry3d JSON"))
            # 校本题库归属：为空表示公共题库，非空表示该校私有题目
            if "school_id" not in columns:
                conn.execute(
                    text(
                        "ALTER TABLE question ADD COLUMN school_id INTEGER "
                        "REFERENCES school(id) ON DELETE SET NULL"
                    )
                )
                conn.execute(
                    text("CREATE INDEX IF NOT EXISTS ix_question_school_id ON question (school_id)")
                )

        if "wrong_question" in tables:
            columns = {column["name"] for column in inspector.get_columns("wrong_question")}
            if "review_stage" not in columns:
                conn.execute(
                    text("ALTER TABLE wrong_question ADD COLUMN review_stage INTEGER NOT NULL DEFAULT 0")
                )
            if "next_review_at" not in columns:
                conn.execute(text("ALTER TABLE wrong_question ADD COLUMN next_review_at DATETIME"))
            # 存量错题安排到「首次复习」：入库后 1 天
            conn.execute(
                text(
                    "UPDATE wrong_question SET next_review_at = datetime(created_at, '+1 day') "
                    "WHERE next_review_at IS NULL AND mastery < 2"
                )
            )
