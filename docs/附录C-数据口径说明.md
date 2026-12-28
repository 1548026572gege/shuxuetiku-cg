# 附录 C　数据口径说明

> 更新：2026-12-28　｜　统计时点：2026-12-28　｜　数据源：本地库 `backend/data/shuxuetiku.db`
> 本文是项目数字的**唯一权威口径**，其他文档引用本文，不再各自统计。

## 一、权威数字

| 指标 | 数值 | 说明 |
| --- | ---: | --- |
| 题目总数 | **16,293** | 公开 16,290 + 校本 3 |
| 其中：真题 | 16,265 | 含 3 道校本真题副本 |
| 其中：母题 | 13 | 示范内容 |
| 其中：变式 | 15 | 示范内容，母题关联 16 条 |
| 试卷 | **768** | `distinct(year, paper)`，年份区间 1952—2026 |
| 近 10 年题量（2016 起） | 2,849 | 抽检与试点优先层 |
| 知识节点 | **256** | 12 模块 / 35 章 / 133 考点 / 76 题型 |
| 题目挂考点 | 16,145（99.1%） | 考点关联 34,390 条，平均 2.13 条/题；148 道旧大纲题按约定不再挂考点 |
| 配图 | 2,599 | 覆盖 2,589 道题，无缺图 |
| 答案 / 解析 / 分值覆盖 | 100% | 字段非空的覆盖率；本机发布库三项均为 0 缺失，从零重建时上游 LaTeX 约有 3% 缺解析（见 README「题库数据」口径说明） |
| 客观题答案可机判率 | **99.92%** | 客观题 11,225 道，可机判 11,216 道；例外 9 道见验收记录第十六节 |
| 专题课程 | 125 | AI 生成初稿，待抽检 |
| 校本题库 | 3 | 示范中学，从主库导入 |
| 演示账号 | 6 | student / teacher / school / tester / demo 等 |

## 二、口径定义

- **题目总数**：`question` 表全部记录，含校本题目，不含草稿与下线内容（当前无草稿状态题）。
- **公开题库**：`school_id IS NULL` 的题目。
- **校本题目**：`school_id IS NOT NULL`，按学校隔离，不参与公开检索统计。
- **试卷**：以 `(year, paper)` 去重计数，只要该年该卷有题即计 1 套；**不含**教师自建卷（`paper` 表）与班级作业。
- **母题 / 变式**：以 `origin` 字段区分（"母题" / "变式"），与普通真题分开统计。
- **知识节点**：`knowledge_point` 按 `level` 1—4 分别计数，12 个模块全部对应新课标；新课标已删减的旧大纲内容（算法与程序框图、极限与连续、定积分、行列式与线性方程组、代数式与方程、平面几何与几何证明）不再单设模块，原 148 道相关真题保留在题库中但主考点为空。注意 `seed()` 只建 12/35/133/**75** = 255 个节点，第 76 个题型由 `scripts/sync_topics.py` 按 `knowledge_tree.TOPICS` 补齐，故「256」这个数必须在跑完同步脚本后才成立。
- **覆盖率**：仅表示字段非空且非空白。**不等于正确率**：正确性需要人工抽检，抽检机制与结果见 [验收测试记录](./验收测试记录.md) 第十二节。
- **验收项**：功能验收 79 项为「可观测行为通过」的计数（接口 39 + 浏览器 UI 9 + 教学链路 10 + Windows 壳 7 + Android 静态 6 + 模拟器 8）；AI 批改评测 120 次调用单独统计，**不混入** 79 项。
- **客观题可机判率**：客观题（单选 1、多选 2、填空 3）中，判分逻辑 `services/judge.py` 能给出对错的题占比——选择题答案含 A—E 字母且有选项（选项为图片的题按配图放行），填空题答案非空且不是「见解析」等占位。**不等于答案正确率**，只表示作答后能否自动判分；口径与 `scripts/audit_answer_machineable.py`、质量看板 `answer_machineable` 指标一致。
- **性能基线**：在开发机（Windows、本机回环、SQLite、uvicorn 单进程）测得，只作趋势参考，不等于生产容量。

## 三、与历史文档的差异说明

| 历史写法 | 差异原因 | 处理 |
| --- | --- | --- |
| 16,272 题 | 免费版改造前的旧统计 | 以 16,293 为准，旧文只作历史记录 |
| 16,275 题 | 验收时的快照（含校本 3 道，未含新增母题/变式） | 验收记录保留当时快照，当前值见本文 |
| 16,297 题 / 770 套卷 | AI 代理体验测试留下的 4 道导入题（`IMPORT-1-01`—`IMPORT-4-01`）计入真题与卷别 | 已按「彻底删除」清理（`scripts/purge_ai_test_imports.py`），题库回到 16,293、试卷 768 |
| 14 个模块 | 设计方案第 4.1 节列出 14 项建议模块 | 实际入库 13 个模块，第 7 项拆为「平面向量」与「复数」后合并为 M06，第 14 项「数学建模/文化/新情境」不单列模块，融入相关章节；2026-12-28 再删除第 13 个「旧大纲专题」模块，现为 **12 模块 / 256 节点** |
| 13 模块 / 264 节点 / 考点覆盖 100% | 「旧大纲专题」承载新课标删减内容，按用户决定彻底删除（含种子常量、`link_kp_legacy.py` 与库内 8 个节点） | 现为 12 模块 / 256 节点，题目挂考点 16,145 道（99.1%），148 道旧大纲题主考点置空，见 [验收测试记录](./验收测试记录.md) 第十七节 |
| 768 套卷 vs 765 套 | 后者为早期上游仓库计数，未含后续补入卷 | 以 `distinct(year, paper)` = 768 为准 |
| 「全部功能免费」 | 早期含计费模块，现已删除 | 当前无计费代码路径，`/api/billing` 返回 404 |

## 四、复核方法

```bash
# 题目与来源分布
sqlite3 backend/data/shuxuetiku.db "select origin, count(*) from question group by origin;"

# 试卷数
sqlite3 backend/data/shuxuetiku.db "select count(*) from (select distinct year, paper from question where year is not null);"

# 知识节点分层
sqlite3 backend/data/shuxuetiku.db "select level, count(*) from knowledge_point group by level;"

# 字段覆盖率
sqlite3 backend/data/shuxuetiku.db "select sum(answer is null or trim(answer)='') as 缺答案,
  sum(analysis is null or trim(analysis)='') as 缺解析, sum(score is null) as 缺分值 from question;"
```

内容正确性抽检：

```bash
cd backend
python scripts/quality_sample.py --per-stratum 10 --seed 20261228
python scripts/review_sample.py --seed 20261228 --out scripts/reports/review_25.md
python scripts/review_sample.py --per-stratum 10 --seed 20261228 \
    --verdicts scripts/data/review_50_verdicts.json \
    --verdicts-b scripts/data/review_50_verdicts_b.json --out scripts/reports/review_50.md
```

客观题可机判率：

```bash
cd backend
python scripts/audit_answer_machineable.py                      # 分类统计与样本
python scripts/audit_answer_machineable.py --csv answer_audit.csv  # 全量清单
```

抽检脚本按「近 10 年真题 / 早期真题 / 母题变式 / 校本 / 结构化几何题」分层随机取样，输出字段完整性、公式配平、分值范围、配图存在性等机器可判定项；`review_sample.py` 用同一分层与种子导出复核单，AI 两遍结论与教师签字列一并落表（`--teacher` / `--signed-at` 回填签名）。首轮 25 道（独立题 23 道）未发现数学错误，另有 4 类数据瑕疵；扩容后 50 行（独立题 47 道）数学错误 0，其中 2 道复算存疑题已按原卷核对并修正题面/解析（`scripts/fix_review_50_pending.py`），详见 [验收测试记录](./验收测试记录.md) 第 12.1、12.2 节。**这仍不等于全库正确率**：两遍复核均由 AI 完成，教师签署为 wxj 与 zbh 双人签署（2026-12-28）。
