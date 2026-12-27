-- 余额账户与扣费流水（按量计费）
-- 对应《进度跟踪表》第六章：学生版 / 教师版 / 学校版 / 测试版统一「预充值 + 按量扣费」
-- 方言：SQLite（默认库）；PostgreSQL 迁移说明见文件末尾
-- 金额单位：元；NUMERIC(14,4) 可容纳测试版 0.001 元级单价

PRAGMA foreign_keys = ON;

-- ---------------------------------------------------------------
-- wallet：余额账户
--   owner_type = user   → 学生版 / 教师版 / 测试版（挂在个人账号）
--   owner_type = school → 学校版（校级余额池）
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS wallet (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_type            VARCHAR(8)  NOT NULL DEFAULT 'user',
    user_id               INTEGER     REFERENCES "user"(id)  ON DELETE CASCADE,
    school_id             INTEGER     REFERENCES school(id)  ON DELETE CASCADE,
    -- student / teacher / school / test
    plan_code             VARCHAR(16) NOT NULL DEFAULT 'student',
    balance               NUMERIC(14,4) NOT NULL DEFAULT 0,   -- 可用余额
    frozen                NUMERIC(14,4) NOT NULL DEFAULT 0,   -- 进行中请求的预冻结金额
    -- active 正常 / frozen 冻结（欠费风控）/ closed 已注销
    status                VARCHAR(16) NOT NULL DEFAULT 'active',
    -- 测试版单日调用上限（NULL 表示不限制）
    daily_limit           INTEGER,
    daily_used            INTEGER     NOT NULL DEFAULT 0,
    daily_date            DATE,
    -- 余额提醒阈值：学生 5 元、教师 20 元、学校 200 元
    low_balance_threshold NUMERIC(10,2) NOT NULL DEFAULT 5.00,
    created_at            DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at            DATETIME    NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (owner_type IN ('user', 'school')),
    CHECK (plan_code IN ('student', 'teacher', 'school', 'test')),
    CHECK (balance >= 0),
    CHECK (frozen >= 0),
    CHECK (
        (owner_type = 'user'   AND user_id IS NOT NULL AND school_id IS NULL) OR
        (owner_type = 'school' AND school_id IS NOT NULL AND user_id IS NULL)
    )
);

-- 一个用户 / 一所学校只保留一个余额账户
CREATE UNIQUE INDEX IF NOT EXISTS uq_wallet_user
    ON wallet(user_id) WHERE user_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS uq_wallet_school
    ON wallet(school_id) WHERE school_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_wallet_plan_status ON wallet(plan_code, status);

-- ---------------------------------------------------------------
-- wallet_ledger：扣费 / 充值流水（每次消耗一条，支持按维度出明细）
--   amount = quantity * unit_price，正数入账、负数扣费
--   request_id 为幂等键：同一请求只记一条
-- ---------------------------------------------------------------
CREATE TABLE IF NOT EXISTS wallet_ledger (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    wallet_id     INTEGER     NOT NULL REFERENCES wallet(id) ON DELETE CASCADE,
    -- recharge 充值 / consume 消费 / refund 退回 / adjust 人工调整
    entry_type    VARCHAR(16) NOT NULL,
    -- 计费项：ai_analysis / ai_grade / ai_variant / teacher_grade /
    --        assignment_publish / import_question / export_pdf /
    --        export_answer_sheet / export_blueprint / export_report / storage_overage
    item_code     VARCHAR(32),
    quantity      NUMERIC(12,3) NOT NULL DEFAULT 1,   -- 次数 / 份 / 题 / GB·月
    unit_price    NUMERIC(12,4) NOT NULL DEFAULT 0,   -- 单价（按版本取值后固化，便于对账）
    amount        NUMERIC(14,4) NOT NULL,             -- 实际金额，扣费为负
    balance_after NUMERIC(14,4) NOT NULL,             -- 记账后余额
    -- 关联对象：question / paper / assignment / import_batch / export_task
    related_type  VARCHAR(16),
    related_id    INTEGER,
    request_id    VARCHAR(64),                        -- 幂等键，可为空（充值等）
    operator_id   INTEGER REFERENCES "user"(id) ON DELETE SET NULL,
    note          VARCHAR(255),
    created_at    DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CHECK (entry_type IN ('recharge', 'consume', 'refund', 'adjust')),
    CHECK (quantity > 0),
    CHECK (amount <= 0 OR entry_type <> 'consume')
);

-- 同一请求只扣一次
CREATE UNIQUE INDEX IF NOT EXISTS uq_ledger_request
    ON wallet_ledger(wallet_id, request_id) WHERE request_id IS NOT NULL;
-- 明细查询：按账户 + 时间、按计费项 + 时间、按关联对象
CREATE INDEX IF NOT EXISTS idx_ledger_wallet_time ON wallet_ledger(wallet_id, created_at);
CREATE INDEX IF NOT EXISTS idx_ledger_item_time   ON wallet_ledger(item_code, created_at);
CREATE INDEX IF NOT EXISTS idx_ledger_related     ON wallet_ledger(related_type, related_id);

-- ---------------------------------------------------------------
-- 参考：各版本单价（元），由服务端配置写入，不落库
--   计费项                     学生版  教师版  学校版  测试版
--   ai_analysis                0.30   0.30   0.30   0.03
--   ai_grade                   0.50   0.50   0.50   0.05
--   ai_variant                 0.30   0.30   0.30   0.03
--   teacher_grade               —     0.20   0.20   0.02
--   assignment_publish          —     0.10   0.10   0.01
--   import_question             —     0.01   0.01   0.001
--   export_pdf                 1.00   1.00   1.00   0.10
--   export_answer_sheet        2.00   2.00   2.00   0.20
--   export_blueprint            —     1.50   1.50   0.15
--   export_report              1.00   1.00   1.00   0.10
--   storage_overage（GB·月）    5.00   5.00   5.00   0.50
-- ---------------------------------------------------------------

-- PostgreSQL 迁移说明：
--   1) INTEGER PRIMARY KEY AUTOINCREMENT → INTEGER GENERATED BY DEFAULT AS IDENTITY PRIMARY KEY
--   2) DATETIME → TIMESTAMPTZ，CURRENT_TIMESTAMP 不变
--   3) 部分唯一索引语法一致；如需按月分区可改为声明式分区
--   4) "user" 为保留字，需保持双引号；建议正式环境改名 app_user
