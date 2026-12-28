# AI 代理测试体验报告（数学题库）

> 依据：`docs/AI代理测试体验单.md`（2026-12-28 版）
> 执行方式：本地浏览器自动化 + API 只读/业务调用 + SQLite 只读核对
> 截图证据目录：`.screenshots/ai_agent_test/`
> 基线核对：`question_total=16293`、`paper_total=768`、`kp_total=264`（13/36/139/76）、`question_figure=2599`、`pytest -q` 34 passed；健康接口 `GET /api/home`、`/docs`、`/api/search/health` 均 200。AI 调用合计 **5 次**（上限 10 次）。

## 结论表

| 编号 | 结论 | 摘要（≤40 字） | 证据位置 |
| --- | --- | --- | --- |
| A-01 | PASS | 首页 16293 题 / 768 卷 / 264 考点 / 161 天，与 /api/home 一致 | shot-a01.png |
| A-02 | PASS | student 登录成功，/api/auth/me role=student | shot-a02.png |
| A-03 | PASS | 刷新保持登录态，未跳回登录页 | shot-a02.png |
| A-04 | FAIL | 题库首屏每页 8 条，低于判据 ≥10 条 | shot-a04.png |
| A-05 | PASS | /questions/16265 题干/选项/公式渲染正常，解析按钮可用 | shot-a05.png |
| A-06 | PASS | /knowledge 四级树可展开，顶层模块数 13 | shot-a06.png |
| A-07 | PASS | /abc 显示 404 页面，不白屏 | shot-a07.png |
| A-08 | PASS | 控制台 level=error 匹配 0 条 | BrowserConsole |
| B-01 | FAIL | 「函数」检索有结果与分页，但无高亮 mark/highlight 字段 | shot-b01.png |
| B-02 | PASS | 年份+卷别+题型+难度组合筛选 URL 带参可复现，重置恢复 | shot-b01.png |
| B-03 | PASS | 单选正确判分，POST /api/answers 200（id=84） | 响应 JSON |
| B-04 | PASS | 单选错误判错并自动进错题本（id=85 / wrong_question 24） | 响应 JSON |
| B-05 | FAIL | 填空空串/空白答案均 200（id=86、87），未拦截 | 响应 JSON |
| B-06 | FAIL | 解答题文字作答提交 answer=null 且自评直接判分 | shot-b10.png / 响应 JSON |
| B-07 | PASS | 错题本含 B-04 题，PATCH reason 保存后 UI 可见（无 UI 编辑入口） | shot-b07.png |
| B-08 | PASS | 收藏与取消收藏刷新状态一致（favorite 4 已删除） | 响应 JSON |
| B-09 | PASS | 新建学习计划 id=2 并更新进度 10 | shot-b09.png |
| B-10 | PASS | /answers/history 分页明细可看（page1/page2） | shot-b10.png |
| B-11 | PASS | /recommend 推荐 10 题，可跳详情，声明纯规则引擎 | 页面快照 |
| B-12 | PASS | 390×844 底部标签栏 5 项，scrollWidth=390 无横向滚动 | shot-b12-top.png / shot-b12-bottom.png |
| C-01 | PASS | /papers 768 套真题卷可查 | shot-c01.png |
| C-02 | PASS | 2026年全国II卷 19 小题、130 分，分节预览 | shot-c02.png |
| C-03 | PASS | 按规则组卷预览 9 题，与配置一致 | shot-c03.png |
| C-04 | PASS | 保存自建卷 id=4「测试代理组卷验证卷」 | shot-c04.png |
| C-05 | FAIL | 移除一题后仍报 9 题/69 分，实际 8 题/57 分 | shot-c04.png + SQLite |
| C-06 | PASS | 打印预览题目/答案/解析三版可切换，A4 排版公式正常 | shot-c06.png |
| C-07 | PASS | export.pdf 200（96795 B）、export.html 200、答题卡 200 | 响应 JSON |
| C-08 | PASS | 限时模拟交卷 200，成绩 10/70、待批改 5 题可复盘 | shot-c08.png |
| D-01 | PASS | /teacher 待审 10、待批改 29、题量 16293 与接口一致 | shot-d01.png |
| D-02 | PASS | 批改作答 91 得 10/10 并回写评语；重复批改 409 | shot-d02.png + 响应 JSON |
| D-03 | PASS | 超满分 99 与负分 -1 均 400「分数需在 0—10 之间」 | 响应 JSON |
| D-04 | PASS | /grading/students 可按学生查看整卷与逐题原文 | shot-d04.png |
| D-05 | PASS | /quality 8 类异常统计与分页正常（选项异常 12 / 缺配图 67） | shot-d05.png |
| D-06 | PASS | /dashboard 规模/趋势/Top 榜有数据，/api/analytics/overview 200 | shot-d06.png |
| D-07 | FAIL | 1 题 LaTeX 导入成功；同文本重复导入未幂等，共新增 2 题 | shot-d07.png / shot-d07-draft.png |
| D-08 | PASS | school 账号 /schools 示范中学 3 题校本题库与邀请码可见 | shot-d08.png |
| D-09 | FAIL | 建班/布置/加入/完成名单通过；填「用时」提交抛 TypeError | shot-d09.png + BrowserConsole |
| D-10 | PASS | 审核记录 3 条可查；导入题版本列表与回滚成功（v3→v1） | shot-d10.png + 响应 JSON |
| E-01 | PASS | deepseek-chat 已保存，Key 掩码，响应无完整 Key | shot-e01.png |
| E-02 | PASS | 测试连接 200「连接成功，模型回复：ok」（1 次调用） | shot-e02.png |
| E-03 | PASS | AI 分步解析 200，四步推导 `$...$` 正常，无代码块残留 | shot-e03.png |
| E-04 | PASS | 部分作答 7/10，points 3 项（3/3、3/3、1/4），建议完整 | shot-e04.png |
| E-05 | PASS | 「略」作答 0/10，4 个得分点均 0，与 E-04 形成对照 | shot-e05.png |
| E-06 | PASS | 变式生成 1 道（x+9/x），题干/答案/解析完整且非母题原题 | shot-e06.png |
| F-01 | FAIL | student 导航无入口，但直接输 /grading 可进入待批改页 | shot-f01.png |
| F-02 | PASS | student POST /api/grading/90 → 403「仅教师账号可使用该功能」 | 响应 JSON |
| F-03 | PASS | 未登录 GET/POST /api/answers → 401「请先登录」 | 响应 JSON |
| F-04 | PASS | 伪造 Token GET /api/auth/me → 401 | 响应 JSON |
| F-05 | FAIL | student 调质量/数据看板均 200 返回全库统计，权限放行 | 响应 JSON |
| F-06 | PASS | 不存在题目 99999999 → 404 且页面友好不白屏 | shot-f06.png |
| F-07 | PASS | GET /api/billing/plans → 404「Not Found」 | 响应 JSON |
| F-08 | PASS | 无 Key 新账号 POST /api/ai/solve/9 → 400「请先在 AI 设置页配置模型」 | 响应 JSON |
| G-01 | PASS | 1360×900 首页/题库导航分组正常，scrollWidth=1360 | shot-g01-home.png / shot-g01-questions.png |
| G-02 | PASS | 768×900 首页/题库不塌陷，scrollWidth=768 无横向溢出 | shot-g02-home.png / shot-g02-questions.png |
| G-03 | BLOCKED | 桌面壳产物存在，但启动 46s 无窗口句柄与内部服务端口，GUI 不可测 | 进程/端口检查 |
| G-04 | BLOCKED | adb 可用但 devices 列表为空，无设备/模拟器 | `adb devices` |
| G-05 | PASS | assetUrl/rewriteAssets 补全 /static 与 /uploads；配图 GET 200（代码级） | frontend/src/api/base.ts + 响应 JSON |
| H-01 | PASS | /api/home 30 次：P50 583.8ms / P95 640.4ms / max 665.3ms | 本地串行计时 |
| H-02 | PASS | /api/questions?page=1&page_size=20 30 次：P95 612.8ms / max 616.0ms | 本地串行计时 |
| H-03 | PASS | 首页 28 个资源，最慢 /api/home 123ms，无 >3s 请求 | performance entries |

统计：**PASS 49 / FAIL 9 / BLOCKED 2**（共 60 项）

## 缺陷清单

### D-1 [P1] 解答题文字作答未提交到后端，自评直接判分（B-06）
- 复现：`student` 或 `ai_agent_verify01` 打开 `/questions/9`，填写「写下解答过程」文本框，点「我答对了」自评。
- 实际：`POST /api/answers` 返回 `id=89, answer=null, is_correct=true, auto_judged=false`；作答未进入待批改。
- 预期：文字作答写入 `answer`，状态为待批改，不由学生自评直接给分。
- 证据：`frontend/src/views/QuestionDetailView.vue`（`answer: isChoice.value ? ... : isFill.value ? ... : null`）、`backend/app/services/answers.py:submit_answer`。
- 影响范围：全部解答题/主观题学习主流程；教师批改与成绩统计失真。

### D-2 [P1] 自建卷移除题目后总分与题数未重算（C-05）
- 复现：`/papers/custom/4` 调整第 1 题分值 5→8 后，移除第 9 题（`DELETE /api/papers/custom/4/items/33`）。
- 实际：接口与 `GET /api/papers/custom/4` 仍返回 `question_count=9, total_score=69`；SQLite `paper_item` 仅 8 条且分值和 `57.0`。打印页、答题卡同步显示旧元数据。
- 预期：题数 8、总分 57，页面与导出一致。
- 证据：`backend/app/api/v1/endpoints/paper_custom.py:delete_item`、`backend/app/services/paper.py:recalc_paper`、SQLite 只读查询。
- 影响范围：自建卷编辑、打印预览、PDF/HTML 导出、答题卡。

### D-3 [P1] 学生可直接进入教师批改页且教师看板接口放行（F-01、F-05）
- 复现：`student` 登录后直接访问 `/grading`；以 student token 调 `GET /api/quality/overview` 与 `GET /api/analytics/overview`。
- 实际：成功进入「教师批改」待批改列表（29 条）；两接口均 200 并返回全库统计（`question_total=16295`、难度/题型分布等）。`/teacher` 页面明示「演示环境：暂不区分教师角色，所有登录用户均可审核与批改」。
- 预期：前端路由拦截或 403/空数据，按体验单 F-05 若放行应按权限类 P1 提。
- 证据：shot-f01.png、响应 JSON。
- 影响范围：角色隔离、教师端数据可见性；注：写操作 `POST /api/grading/{id}` 已正确 403（F-02），故未升级 P0。

### D-4 [P1] 作业「用时」字段导致标记完成崩溃（D-09）
- 复现：`/assignments` 点击「标记完成」，在「用时（分钟，选填）」填 `40` 后点「提交」。
- 实际：控制台报错 `TypeError: duration.value.trim is not a function`（`frontend/src/views/AssignmentsView.vue:50:35`），无网络请求；清空用时后提交成功。
- 预期：选填用时合法提交并回报教师端。
- 证据：BrowserConsole 原文、shot-d09.png、SQLite `assignment_submission id=2 (duration=NULL)`。
- 影响范围：班级作业完成回报。

### D-5 [P2] 题库检索首屏每页 8 条（A-04）
- 复现：打开 `/questions` 观察首屏条目数。
- 实际：`page_size=8`，低于判据 ≥10；API 默认 `page_size=20` 可用。
- 证据：shot-a04.png、`frontend/src/views/QuestionListView.vue`。

### D-6 [P2] 关键词检索无高亮（B-01）
- 复现：`/questions` 检索「函数」。
- 实际：`markCount=0`、`hasHighlightClass=0`，`GET /api/questions?keyword=函数` 返回项无 `highlight` 字段；结果 4326 条且分页正常。
- 预期：命中词高亮显示。
- 证据：shot-b01.png、API 响应 JSON。

### D-7 [P2] 填空题空答案接口未拦截（B-05）
- 复现：`POST /api/answers` 提交 `question_id=20`，`answer=""` 与 `"   "`。
- 实际：均返回 200（`id=86`、`id=87`），`is_correct=null, auto_judged=false`。
- 预期：400 或前端明确提示后拦截。
- 证据：响应 JSON。

### D-8 [P2] 错题本 UI 无错因编辑入口（B-07）
- 复现：打开 `/wrong` 查看任一错题的操作按钮。
- 实际：仅有全部/到期复习/未掌握/复习中/已掌握/重做/标记重做/标记掌握/移出；`PATCH /api/wrong-questions/24` 可改 `reason` 且刷新后 UI 显示新错因，但界面无编辑控件。
- 预期：错因可在页面直接编辑并保存。
- 证据：shot-b07.png、页面快照、PATCH 响应 JSON。

### D-9 [P2] LaTeX 导入重复文本未幂等跳过（D-07）
- 复现：`/imports` 粘贴同一段 1 题 LaTeX（`ai_agent_import.tex`），连续两次「解析并预览 → 确认导入」。
- 实际：批次 #1 与 #2 均「导入完成：新增 1 道，跳过 0 道」，分别生成 `IMPORT-1-01`（id=16298）与 `IMPORT-2-01`（id=16299）。
- 预期：第二次应幂等跳过，新增 0 道。
- 证据：shot-d07-draft.png、shot-d07.png、`GET /api/imports/2`。

### D-10 [P2] 待复核数据瑕疵（非体验单第八节已声明项）
- 自建卷抽中 `2022-全国乙卷理-11`：`question_type=1`（单选）但 `answer="AC"`。
- `/questions/2` 集合题「关联考点」显示 `独立性检验`，疑似知识点错配。
- 证据：页面快照与 SQLite 只读查询；建议维护者复核原始题库。

### D-11 [P3] 原生 `window.confirm` 打断交互与自动化（B-08、C-08）
- 取消收藏与限时模拟交卷存在未答题时使用原生确认框；自动化需先 stub `window.confirm = () => true` 才能继续。建议替换为页面内确认组件。

## 数据变更说明

- 新建测试账号（保留，不删除）：`ai_agent_verify01`（id=7）、`ai_agent_f08_verify`（id=8），均 `role=student`。
- 新增作答：`user_answer` id=84~110（共 27 条，user_id=7）。其中 id=90 为转义破坏的测试记录，id=91 为完整待批改主观题（已由教师批改 10/10，评语已回写）；id=92~110 为限时模拟整卷作答，对应 `paper_record` id=4（成绩 10/70）。
- 错题：新增 `wrong_question` id=24（题 5）与 id=25~36（模拟错题）；id=24 原因更新为「测试代理：复数模计算失误」。
- 收藏：新增 `favorite` id=4 后已取消，最终无新增保留。
- 学习计划：新增 `study_plan` id=2「冲刺计划：高频考点专项突破」，进度 10。
- 自建试卷：新增 `paper` id=4「测试代理组卷验证卷」（元数据 9 题/69 分，实际 8 题/57 分，见 D-2）。
- 导入批次与题目：批次 #1、#2（`ai_agent_import.tex`），新增题目 id=16298 `IMPORT-1-01`、16299 `IMPORT-2-01`；版本回滚测试在 id=16298 上新增版本 id=14643~14645；审核记录新增 `content_audit` id=12~20（E 节 AI 调用写入）。
- 班级/作业：新增班级 id=2「测试代理班级」（邀请码 `BHCC6BS3`）、作业 id=2「测试代理作业」；`student`（user_id=4）加入并提交完成（`assignment_submission` id=2）。
- 并发说明：测试期间另有非本代理的并发会话写入 `paper` 5/6、`class_group` 3「测试代理验收班-20261228」、`assignment_submission` 3，未计入本代理变更，交由维护者决定去留。
- 未触碰：既有 4 个演示账号（`student`/`teacher`/`school`/`tester`）资料与密码、既有正式题库、既有试卷/班级/学校；未执行任何红线脚本或全库重建接口。
- 退出清理：已退出所有账号登录，桌面壳进程已终止；前后端服务（8001/5173）为环境预先启动，未停止。
