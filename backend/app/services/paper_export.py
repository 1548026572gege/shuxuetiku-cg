"""试卷导出：生成可打印的 HTML（题目版 / 答案版 / 解析版）。"""

import html
import re
from datetime import date

from app.core.constants import QUESTION_TYPES
from app.models.paper import Paper, PaperItem
from app.services.paper import SECTION_ORDER

VERSION_LABELS: dict[str, str] = {
    "question": "题目版",
    "answer": "答案版",
    "analysis": "解析版",
}

SECTION_TITLES = ["一", "二", "三", "四", "五", "六", "七", "八", "九", "十"]

PAGE_STYLE = """
@page { size: A4; margin: 16mm 15mm 14mm; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body {
  font-family: "Songti SC", "SimSun", "Noto Serif SC", serif;
  font-size: 11.5pt;
  line-height: 1.9;
  color: #111;
  background: #fff;
}
.page { max-width: 180mm; margin: 0 auto; padding: 8mm 0 12mm; }
.paper-head { text-align: center; border-bottom: 2px solid #222; padding-bottom: 10px; margin-bottom: 14px; }
.paper-title { font-size: 19pt; font-weight: 700; letter-spacing: 0.08em; margin: 0 0 4px; }
.paper-subtitle { font-size: 10.5pt; color: #555; margin: 0 0 8px; }
.paper-meta { display: flex; justify-content: center; gap: 26px; font-size: 10pt; color: #333; }
.fill-line { display: flex; justify-content: space-between; gap: 18px; font-size: 10pt; margin-top: 10px; }
.fill-line span { border-bottom: 1px solid #333; min-width: 120px; padding-bottom: 2px; text-align: center; }
.section-head { font-weight: 700; font-size: 12.5pt; margin: 18px 0 8px; padding-left: 2px; }
.question { margin: 0 0 12px; break-inside: avoid; page-break-inside: avoid; }
.question.long { break-inside: auto; page-break-inside: auto; }
.q-line { display: flex; align-items: flex-start; gap: 4px; }
.q-no { font-weight: 700; min-width: 26px; }
.q-score { color: #555; font-size: 9.5pt; margin-left: 2px; }
.q-stem { flex: 1; }
.q-stem p { margin: 0; }
.options { display: grid; grid-template-columns: 1fr 1fr; gap: 2px 18px; margin: 4px 0 0 26px; }
.options.wide { grid-template-columns: 1fr; }
.opt { display: flex; gap: 6px; }
.opt-key { font-weight: 700; }
.answer-space { height: 44mm; margin: 4px 0 0 26px; border-bottom: 1px dashed #ddd; }
.answer-space.short { height: 16mm; }
.figures { display: flex; flex-wrap: wrap; gap: 10px; margin: 6px 0 0 26px; }
.figures img { max-width: 100%; max-height: 58mm; border: 1px solid #e2e2e2; padding: 3px; background: #fff; }
.answer-block, .analysis-block { margin: 6px 0 0 26px; padding: 8px 10px; font-size: 10.5pt; line-height: 1.85; }
.answer-block { background: #f4f9f5; border-left: 3px solid #4c8a67; break-inside: avoid; }
.analysis-block { background: #f6f8fb; border-left: 3px solid #4d7ba3; }
.tag { font-weight: 700; color: #1f4e79; margin-right: 6px; }
.analysis-title { font-weight: 700; margin: 6px 0 2px; color: #1f4e79; }
.paper-foot { margin-top: 18px; padding-top: 8px; border-top: 1px solid #ccc; font-size: 9pt; color: #666; text-align: center; }
.toolbar {
  position: sticky; top: 0; z-index: 10; display: flex; gap: 10px; align-items: center;
  padding: 10px 16px; background: #1f4e79; color: #fff; font-family: -apple-system, "Microsoft YaHei", sans-serif;
  font-size: 13px;
}
.toolbar button {
  padding: 6px 14px; border-radius: 6px; border: 1px solid rgba(255,255,255,.5);
  background: #fff; color: #1f4e79; cursor: pointer; font-size: 13px;
}
.toolbar span { opacity: .85; }
@media print {
  .toolbar { display: none; }
  .page { padding: 0; }
  body { background: #fff; }
}
"""

KATEX_RENDER_SCRIPT = """
<script>
  document.addEventListener('DOMContentLoaded', function () {
    if (window.renderMathInElement) {
      renderMathInElement(document.body, {
        delimiters: [
          { left: '$$', right: '$$', display: true },
          { left: '$', right: '$', display: false }
        ],
        throwOnError: false,
        strict: false
      });
    }
  });
</script>
"""


def _escape(text: str | None) -> str:
    return html.escape(text or "", quote=False)


def _math_paragraph(text: str | None) -> str:
    content = _escape(text)
    return f"<p>{content}</p>"


def _section_blocks(paper: Paper) -> list[tuple[int, list[PaperItem]]]:
    grouped: dict[int, list[PaperItem]] = {}
    for item in paper.items:
        grouped.setdefault(item.question_type, []).append(item)
    return sorted(grouped.items(), key=lambda pair: SECTION_ORDER.get(pair[0], 9))


def _question_html(
    index: int,
    item: PaperItem,
    version: str,
    figures: dict[int, list[str]] | None = None,
) -> str:
    question = item.question
    score = float(item.score or 0)
    is_long = question.question_type in (4, 5, 6)

    options = ""
    if question.options:
        cells = []
        for option in question.options:
            key = _escape(str(option.get("key", "")))
            text = _escape(str(option.get("text", "")))
            cells.append(f'<div class="opt"><span class="opt-key">{key}.</span><span>{text}</span></div>')
        options = f'<div class="options">{"".join(cells)}</div>'

    space = ""
    if version == "question" and is_long:
        space = '<div class="answer-space"></div>'

    figure_html = ""
    urls = (figures or {}).get(question.id) or []
    stem = question.stem or ""
    if urls:
        # 配图已随题目输出，去掉导入时为缺图预留的提示
        stem = re.sub(r"\s*（配图见原卷）\s*$", "", stem)
        imgs = "".join(
            f'<img src="{_escape(url)}" alt="题目配图" />' for url in urls
        )
        figure_html = f'<div class="figures">{imgs}</div>'

    blocks: list[str] = []
    if version in ("answer", "analysis"):
        blocks.append(
            f'<div class="answer-block"><span class="tag">答案</span>{_escape(question.answer)}</div>'
        )

    if version == "analysis":
        parts: list[str] = []
        if question.analysis:
            parts.append(f'<div class="analysis-title">分步解析</div>{_escape(question.analysis)}')
        if question.board_content:
            parts.append(f'<div class="analysis-title">板书过程</div>{_escape(question.board_content)}')
        if question.tips:
            parts.append(f'<div class="analysis-title">答题技巧</div>{_escape(question.tips)}')
        if question.pitfalls:
            parts.append(f'<div class="analysis-title">易错提醒</div>{_escape(question.pitfalls)}')
        if question.summary:
            parts.append(f'<div class="analysis-title">方法总结</div>{_escape(question.summary)}')
        if parts:
            blocks.append(f'<div class="analysis-block">{"".join(parts)}</div>')

    blocks_html = "".join(blocks)
    long_class = " long" if version == "analysis" else ""

    return (
        f'<div class="question{long_class}">'
        f'<div class="q-line"><span class="q-no">{index}.</span>'
        f'<span class="q-stem">{_math_paragraph(stem)}</span>'
        f'<span class="q-score">（{score:g} 分）</span></div>'
        f"{options}{figure_html}{space}{blocks_html}"
        f"</div>"
    )


def build_paper_html(
    paper: Paper,
    version: str,
    katex_base: str,
    figures: dict[int, list[str]] | None = None,
) -> str:
    version_label = VERSION_LABELS.get(version, "题目版")
    sections = _section_blocks(paper)

    index = 0
    body_parts: list[str] = []
    for section_index, (question_type, items) in enumerate(sections):
        title = SECTION_TITLES[section_index] if section_index < len(SECTION_TITLES) else str(section_index + 1)
        type_label = QUESTION_TYPES.get(question_type, "综合题")
        section_score = sum(float(item.score or 0) for item in items)
        body_parts.append(
            f'<div class="section-head">{title}、{type_label}（共 {len(items)} 小题，共 {section_score:g} 分）</div>'
        )
        for item in items:
            index += 1
            body_parts.append(_question_html(index, item, version, figures))

    subtitle = (
        f'<p class="paper-subtitle">{_escape(paper.subtitle)}</p>' if paper.subtitle else ""
    )
    duration = f"<span>考试时间：{paper.duration} 分钟</span>" if paper.duration else ""
    stage = f"<span>复习阶段：{_escape(paper.stage)}</span>" if paper.stage else ""

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<title>{_escape(paper.title)} · {version_label}</title>
<link rel="stylesheet" href="{katex_base}/katex.min.css" />
<style>{PAGE_STYLE}</style>
</head>
<body>
<div class="toolbar">
  <button onclick="window.print()">打印 / 另存为 PDF</button>
  <span>版本：{version_label} · 共 {paper.question_count} 题 · 满分 {float(paper.total_score or 0):g} 分</span>
</div>
<div class="page">
  <div class="paper-head">
    <h1 class="paper-title">{_escape(paper.title)}</h1>
    {subtitle}
    <div class="paper-meta">
      <span>满分：{float(paper.total_score or 0):g} 分</span>
      {duration}
      <span>共 {paper.question_count} 小题</span>
      {stage}
    </div>
    <div class="fill-line">
      <span>姓名：</span><span>班级：</span><span>学号：</span><span>得分：</span>
    </div>
  </div>
  <div class="paper-body">
    {"".join(body_parts)}
  </div>
  <div class="paper-foot">
    本试卷由数学题库系统生成 · {date.today().isoformat()} · {version_label} · 仅供教学与学习使用
  </div>
</div>
<script src="{katex_base}/katex.min.js"></script>
<script src="{katex_base}/contrib/auto-render.min.js"></script>
{KATEX_RENDER_SCRIPT}
</body>
</html>"""
