# 数学题库 · 高考数学真题与母题变式学习平台

以真题为根、以母题为纲、以变式为径的学习平台。收录 1977—2026 年高考数学真题与母题变式，配套知识体系、专题课程、智能组卷、限时模拟、错题复习与教师批改。平台为免费版，AI 功能需自行配置模型 API Key。

- 前端：Vue 3 + TypeScript + Vite（KaTeX 公式、JSXGraph 几何、Three.js 立体几何）
- 后端：FastAPI + SQLAlchemy 2.0 + SQLite（可切 PostgreSQL）
- 形态：网页版、Windows 桌面版（Electron）、安卓端（Capacitor）

## 功能概览

| 模块 | 能力 |
| --- | --- |
| 题库 | 16,293 道题 / 768 套卷，按年份、卷别、题型、难度、考点多维筛选，全文检索高亮 |
| 学习 | 知识体系四级树（模块—章节—考点—题型）、专题课程、题型专题、母题变式、知识追踪 |
| 练习 | 在线作答即时判分、错题本（错因/重做/掌握度）、收藏、学习计划与学习报告 |
| 组卷 | 智能组卷预览、试卷保存、A4 打印（题目版 / 答案版 / 解析版）、LaTeX PDF 导出、答题卡 |
| 模拟 | 整卷限时模拟、客观题自动判分、成绩详情逐题复盘、教师阅卷与学生成绩 |
| 教学 | 教师工作台、题目导入、内容审核与版本回滚、质量看板、班级作业、校本题库 |
| AI | 分步解析、解答题批改、变式生成，需自行配置模型 Key（DeepSeek / OpenAI / 自定义），费用由模型商按用量结算 |
| 版本 | 免费版：题库、组卷、导出、教师端等全部功能不收费，不设余额与套餐 |

## 目录结构

```
.
├── backend/                 FastAPI 服务
│   ├── app/
│   │   ├── api/v1/          接口路由（题库、组卷、批改、学校等）
│   │   ├── models/          SQLAlchemy 模型
│   │   ├── schemas/         Pydantic 出入参
│   │   ├── services/        业务逻辑（批改、组卷、AI 调用等）
│   │   └── static/          题目配图与上传目录
│   ├── scripts/             数据导入、配图渲染、种子数据等脚本
│   ├── sql/                 建表 SQL 与 Java 实体参考实现
│   ├── data/                本地 SQLite 数据库（不入库）
│   └── requirements.txt
├── frontend/                Vue 3 前端
│   ├── src/
│   │   ├── api/             接口封装与运行时服务器地址
│   │   ├── views/           页面
│   │   ├── components/      通用组件（公式、几何、图表）
│   │   └── layouts/         站点骨架与响应式导航
│   ├── electron/            桌面端主进程
│   ├── android/             Capacitor 安卓工程
│   └── capacitor.config.json
├── docs/                    设计、部署与进度文档
├── release/                 本地打包产物（不入库）
├── ATTRIBUTION.md           题目来源与开放许可声明
└── LICENSE                  MIT
```

## 快速开始

环境要求：Python 3.12+、Node.js 20.19+。

### 1. 启动后端

```bash
cd backend
python -m venv .venv
.venv/Scripts/activate        # Windows；macOS/Linux 用 source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --host 0.0.0.0 --port 8001
```

首次启动会自动建表并初始化字典数据。接口文档：`http://127.0.0.1:8001/docs`。

### 2. 启动前端

```bash
cd frontend
npm install
npm run dev
```

打开 `http://127.0.0.1:5173`，开发服务器已把 `/api`、`/static` 代理到 8001。

### 3. 演示账号

执行一次种子脚本即可重建三个演示账号（幂等，重复运行不会重复建校）：

```bash
cd backend
python scripts/seed_accounts.py            # 首次创建
python scripts/seed_accounts.py --reset    # 重置密码与角色
```

| 用户名 | 密码 | 角色 |
| --- | --- | --- |
| `student` | `student123456` | 学生 |
| `teacher` | `teacher123456` | 教师 |
| `school` | `school123456` | 管理员 |

学校账号同时会创建一个「示范中学」并绑定为 owner，可用于校本题库、班级作业等功能。

## 题库数据

仓库只包含代码，不包含题库数据与配图。数据需从原始 LaTeX 仓库导入，**按下面顺序全部执行**（漏掉任何一步都会导致知识节点、分值、配图或解析不完整）：

```bash
cd backend
python scripts/import_gaokaomath.py            # 真题主库（1952—1965、1977—）
python scripts/import_gaokao_compilation.py    # 汇编卷
python scripts/link_knowledge_points.py        # 题目挂考点（主考点 + 多标签）
python scripts/sync_topics.py                  # 补齐第四级题型（节点 255 → 256）
python scripts/fill_scores.py --apply          # 按题型统一补齐分值（默认只预览）
python scripts/build_fts.py                    # 建全文索引
python scripts/import_models.py --apply        # 导入母题—变式清单并建立关联（默认只预览）
python scripts/seed_lessons.py                 # 生成专题课程初稿
python scripts/render_figures.py               # 渲染 TikZ 配图（有 TeX 环境时）
python scripts/import_bitmap_figures.py --apply # 导入位图配图（无 TeX 环境的替代方案）
python scripts/fill_analysis_from_duplicate.py # 用重复真题的解析补空缺
```

**口径说明**：上文「数据现状」里的 16,293 题 / 768 卷 / 2,599 配图 / 解析覆盖 100% 是本机发布库的数字；从零重建后题量取决于上游 LaTeX 仓库当时的内容，会略少（第三方复现为 16,276 题 / 765 卷 / 2,593 图）。上游有约 3% 的题目没有解析，`fill_analysis_from_duplicate.py` 只能补回一部分，剩余依赖作者本地批次文本（仓库不提供），所以重建库的解析覆盖通常低于 100%。

题目来源与许可说明见 [ATTRIBUTION.md](./ATTRIBUTION.md)。

## 测试与质量

```bash
cd backend
pip install -r requirements.txt -r requirements-dev.txt
python -m pytest                 # 49 个集成用例，使用临时数据库，不碰本地题库
```

- 用例覆盖：空库初始化（`seed()` 建 12 模块知识树、可重复调用）、登录鉴权与令牌校验、选择/多选/填空判分（空答案 400）、错题自动收录与复习阶段、主观题待批改（空白作答 400）、整卷交卷计分（满分含解答题、得分只算客观题）、教师批改回写成绩与满分重算、越界与重复批改、学生越权批改返回 403、卷库分组与整卷预览分节；AI 批改的 JSON 解析（代码块/夹带说明/尾逗号/非法输出）、分数夹取、提示词关键词与 HTTP 400 回退、题目质量看板与答案可机判率。
- CI：`.github/workflows/ci.yml` 在推送与 PR 时跑后端 pytest 与前端 `npm run build`（含 `vue-tsc` 类型检查）。该仓库远端按 SHA 取对象会报 `mismatched algorithms` / `couldn't find remote ref`，因此工作流不用 `actions/checkout`，改为下载 `codeload` 源码包解压。

AI 批改稳定性评测（会真实调用模型、产生费用，需先在某账号的「AI 设置」里配置 Key）：

```bash
python scripts/ai_eval.py --user tester --dry-run   # 只看固定题集
python scripts/ai_eval.py --user tester --limit 5 --repeats 2 --partial --solution
```

脚本会对同一份作答重复采样，统计分数极差与标准差；`--partial` 采样「部分作答」（标准答案前半段），`--solution` 采样「完整解析」（参考解析全文），用来检验按步给分。报告写入 `scripts/reports/`（不入 Git）。

内容质量抽检与接口性能基线（只读，不改数据）：

```bash
python scripts/quality_sample.py --per-stratum 10 --seed 20261228   # 分层抽样做机器可判定检查
python scripts/review_sample.py --seed 20261228                     # 导出 25 道正确性复核单给教师签署
python scripts/bench_api.py --repeat 30                              # 需后端已在 8001 启动
```

抽检结果与性能数据记录在验收测试记录第十二、十三节；抽检只验证结构与可解析性，**不代表数学正确率**。

## 桌面端与安卓端

两个壳都只是前端，运行时需指定后端地址：首次启动会进入「连接服务器」页（网页版没有该入口）。

```bash
cd frontend
npm run desktop:build      # Windows 便携版，产物在 release/
npm run apk:sync           # 构建并同步前端到安卓工程
cd android && ./gradlew assembleDebug   # 产物 app/build/outputs/apk/debug/app-debug.apk
```

安卓端打包需要 JDK 17+ 与 Android SDK（compileSdk 34），并在 `frontend/android/local.properties` 写明 `sdk.dir`。手机连接需后端以 `--host 0.0.0.0` 启动，并放行对应端口。

已构建的安装包见 [Releases](https://github.com/1548026572gege/shuxuetiku-cg/releases)。

## 文档

- [00-项目总览与索引](./docs/00-项目总览与索引.md)：现状摘要、权威数字口径与文档地图（先读这份）
- [数学题库网站设计方案](./数学题库网站设计方案.md)：需求与架构设计
- [附录 B 功能状态清单](./docs/附录B-功能状态清单.md)：功能五态（已实现/部分/未实现/探索/不做）
- [附录 C 数据口径说明](./docs/附录C-数据口径说明.md)：数字口径与复核方法
- [附录 E 内容授权台账](./docs/附录E-内容授权台账.md)：版权与授权核验进度
- [附录 F AI 使用与审核规范](./docs/附录F-AI使用与审核规范.md)：Key 存储、错误分类、审核留痕
- [附录 G 技术选型边界与迁移触发条件](./docs/附录G-技术选型边界与迁移触发条件.md)：何时该换技术
- [附录 H 试点方案与学习效果评估指标](./docs/附录H-试点方案与学习效果评估指标.md)：教学验证设计
- [附录 I 免费版运营成本测算](./docs/附录I-免费版运营成本测算.md)：成本与可持续性
- [部署文档](./docs/部署文档.md)：环境、配置、数据库、扩展方案
- [进度跟踪表](./docs/进度跟踪表.md)：功能明细与完成度
- [验收测试记录](./docs/验收测试记录.md)：四账号接口、UI、教学链路与三端壳内验收（79 项）
- [AI 代理测试体验单](./docs/AI代理测试体验单.md)：交给独立 AI 测试代理的执行单（红线、60 项测试、回报格式）
- [自定义模型调试手册](./docs/自定义模型调试手册.md)：AI 模型接入与排错

## 已知限制

- AI 功能需在「AI 设置」页填入自己的模型 API Key，平台不提供公共 Key、也不代收模型费用
- 桌面端与安卓端为测试包：未做代码签名，APK 使用 debug 签名
- AI 批改按步赋分：以参考解析拆得分点、逐点给分，缺步骤不满分、只写结论最多 20%；但得分点由模型自行拆解，部分作答的分数偏保守，结果仍需教师复核
- 题目分值已按「客观题 5 分 / 主观题 12 分」统一口径补齐，真实卷面个别解答题分值可能不同，需要精确分值时应按原卷覆盖
- 内容正确性只做过机器抽检（41 道）与 25 道预复核（独立题 23 道，未发现数学错误），**不代表全库正确率**，教师双人复核尚未完成
- 母题—变式当前为 13 + 15 道示范内容，规模化扩充仍需要教研投入
- 教师批改接口已限制为教师/管理员，学生调用返回 403；导航中的「教师批改」「学生成绩」仅对教师角色展示

## 许可

代码以 [MIT](./LICENSE) 发布，版权人：吴学健。题目内容版权归原作者所有，使用范围遵循 [ATTRIBUTION.md](./ATTRIBUTION.md) 中列明的 CC BY 4.0 / CC BY-SA 4.0 等协议。
