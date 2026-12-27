# 数学题库 · 高考数学真题与母题变式学习平台

以真题为根、以母题为纲、以变式为径的学习平台。收录 1977—2026 年高考数学真题与母题变式，配套知识体系、专题课程、智能组卷、限时模拟、错题复习与教师批改。平台为免费版，AI 功能需自行配置模型 API Key。

- 前端：Vue 3 + TypeScript + Vite（KaTeX 公式、JSXGraph 几何、Three.js 立体几何）
- 后端：FastAPI + SQLAlchemy 2.0 + SQLite（可切 PostgreSQL）
- 形态：网页版、Windows 桌面版（Electron）、安卓端（Capacitor）

## 功能概览

| 模块 | 能力 |
| --- | --- |
| 题库 | 16,272 道题 / 768 套卷，按年份、卷别、题型、难度、考点多维筛选，全文检索高亮 |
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

仓库只包含代码，不包含题库数据与配图。数据需从原始 LaTeX 仓库导入：

```bash
cd backend
python scripts/import_gaokaomath.py        # 真题主库
python scripts/import_gaokao_compilation.py  # 汇编卷
python scripts/render_figures.py           # 渲染 TikZ 配图
python scripts/build_fts.py                # 建全文索引
python scripts/seed_lessons.py             # 生成专题课程初稿
```

题目来源与许可说明见 [ATTRIBUTION.md](./ATTRIBUTION.md)。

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

- [数学题库网站设计方案](./数学题库网站设计方案.md)：需求与架构设计
- [部署文档](./docs/部署文档.md)：环境、配置、数据库、扩展方案
- [进度跟踪表](./docs/进度跟踪表.md)：功能明细与完成度
- [验收测试记录](./docs/验收测试记录.md)：免费版四账号接口验收结果
- [自定义模型调试手册](./docs/自定义模型调试手册.md)：AI 模型接入与排错

## 已知限制

- AI 功能需在「AI 设置」页填入自己的模型 API Key，平台不提供公共 Key、也不代收模型费用
- 桌面端与安卓端为测试包：未做代码签名，APK 使用 debug 签名
- AI 批改会自行重算参考答案，分数存在波动，结果需教师复核
- 题库分值除部分试卷外仍为空，阅卷时按默认分值展示，可按年份批量补齐

## 许可

代码以 [MIT](./LICENSE) 发布，版权人：吴学健。题目内容版权归原作者所有，使用范围遵循 [ATTRIBUTION.md](./ATTRIBUTION.md) 中列明的 CC BY 4.0 / CC BY-SA 4.0 等协议。
