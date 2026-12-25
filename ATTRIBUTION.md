# 内容来源与开放许可声明

本项目的题目内容分为两部分：**演示用示例题**（由 `backend/app/db/seed.py` 生成）与**导入的历年高考真题**。

## 一、真题来源

### 1.1 1977—2026 年真题（主要来源）

| 项目 | 内容 |
| --- | --- |
| 数据仓库 | [DxAThing/Gaokao-Math-Problems-Compilation](https://github.com/DxAThing/Gaokao-Math-Problems-Compilation) |
| 仓库许可 | [CC BY-SA 4.0（署名—相同方式共享 4.0 国际）](https://creativecommons.org/licenses/by-sa/4.0/deed.zh) |
| 上游来源 | 该仓库声明大部分试题源自 [deekur/gaokaomath](https://github.com/deekur/gaokaomath)（CC BY 4.0），其署名同样需要保留 |
| 导入范围 | 1977—2026 年 752 套试卷，共 16,117 道题（含答案与解析） |
| 题目字段 | `question.source` 记录 `Gaokao-Math-Problems-Compilation · CC BY-SA 4.0 · <仓库链接>` |

> **相同方式共享（SA）要求**：本项目导入的这部分题目属于对原仓库内容的改编，按 CC BY-SA 4.0 分发。若你转载、改造或再发布这部分题目内容，须保留署名、注明修改，并以 CC BY-SA 4.0 或兼容许可继续开放；本项目代码不因内容许可而改变授权方式。

### 1.2 1952—1965 年真题

| 项目 | 内容 |
| --- | --- |
| 数据仓库 | [deekur/gaokaomath](https://github.com/deekur/gaokaomath) |
| 仓库许可 | [CC BY 4.0（署名 4.0 国际）](https://creativecommons.org/licenses/by/4.0/deed.zh) |
| 导入范围 | 1952—1965 年全国卷，共 13 套、141 道题（含原卷参考简答） |
| 题目字段 | `question.source` 记录 `gaokaomath 仓库 · CC BY 4.0 · <仓库链接>` |

该仓库整理者自述部分题目来自下列网站，原始著作权归原命题机构与相应网站所有：

- 学科网（https://www.zxxk.com）
- 天仁报业集团（http://www.trgroup.com.cn）
- 正确教育云（https://www.zqy.com）
- 新浪教育（https://edu.sina.com.cn）
- 中国教育在线（https://www.eol.cn）
- 中国教育和科研计算机网（https://www.edu.cn）
- 万方中国地方志数据库（https://fz.wanfangdata.com.cn/）

## 二、我们对原内容所做的修改

依据 CC BY 4.0 与 CC BY-SA 4.0 的“注明修改”要求，本项目对原素材做了以下处理：

1. 将 LaTeX 排版源码转换为站点可渲染的文本 + `$...$` 公式格式；
2. 去除 `geometry`、字体设置、`\par`、`\hspace` 等纯版面指令，`\choices` 转为 A—D 选项；
3. 移除题面中的 TikZ 插图源码，仅保留为配图渲染准备的源码文件路径；
4. 将仓库自定义宏转为 KaTeX 可渲染写法（如 `\e→\mathrm{e}`、`\bs→\boldsymbol`、`\i→\mathrm{i}`、`\myarc→\overset{\frown}`），`tabular` 转 `array`，列表环境转编号；
5. 1952—1965 部分仅收录附带“参考简答”的试卷；1977—2026 部分收录有答案或解析的全部试卷；
6. 按题型、难度做了启发式标注（由脚本自动判断，未逐题人工校准）；
7. 将 TikZ 配图用 TikZJax（WebAssembly）预渲染为 SVG 并在题目页按顺序展示（一题可多图）；为适配 TikZJax 做了样式注入（尺寸标注、统计图模板）、图内中文标签与符号转写、字号命令清理等兼容处理，图中 Computer Modern 字体随 SVG 内嵌（字体来自 BaKoMa TTF，遵循 LPPL），因此图中文字与原始排版存在差异；渲染失败或尚未覆盖的题目保留“（配图见原卷）”提示。

导入脚本：

- [backend/scripts/import_gaokaomath.py](backend/scripts/import_gaokaomath.py)（1952—1965）
- [backend/scripts/import_gaokao_compilation.py](backend/scripts/import_gaokao_compilation.py)（1977—2026）

```powershell
cd backend
# 1952—1965
.\.venv\Scripts\python.exe scripts\import_gaokaomath.py --repo <gaokaomath 本地路径> --dry-run
.\.venv\Scripts\python.exe scripts\import_gaokaomath.py --repo <gaokaomath 本地路径> --replace

# 1977—2026
.\.venv\Scripts\python.exe scripts\import_gaokao_compilation.py --repo <Compilation 本地路径> --dry-run
.\.venv\Scripts\python.exe scripts\import_gaokao_compilation.py --repo <Compilation 本地路径> --replace
```

## 三、使用范围与免责

1. 本项目当前用于学习、教研与技术演示，未将真题内容用于商业售卖；
2. 若你基于本项目二次分发，请保留本声明与上述署名、许可链接，并继续遵循 CC BY 4.0；
3. 试卷的命题权、汇编权归原命题机构及原发布网站所有，本仓库仅作技术性整理与格式转换；
4. 若权利人认为使用不当，请联系仓库维护者，我们将及时删除相关内容。

> 示例题（seed 数据）为项目自行编写，仅用于功能演示，不代表真实考试内容。
