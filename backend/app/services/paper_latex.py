"""试卷 LaTeX 导出与 Tectonic 编译链路。

- 渲染：把自建试卷写成 ctexart 源码，公式原样保留，配图转为 PDF 可用的位图
- 编译：调用 Tectonic（XeTeX 内核）生成 PDF，运行时缺失时给出明确提示

配图原本是 SVG，LaTeX 无法直接引用，这里用无头浏览器离屏截图缓存为 PNG。
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import BASE_DIR, settings
from app.models.paper import Paper
from app.models.question import QuestionFigure

STATIC_DIR = BASE_DIR / "app" / "static"
PNG_CACHE = BASE_DIR / "data" / "figures_png"

SECTION_TITLES = {
    1: "单项选择题",
    2: "多项选择题",
    3: "填空题",
    4: "解答题",
    5: "解答题",
    6: "解答题",
}
LONG_TYPES = (4, 5, 6)
MATH_RE = re.compile(r"(\$[^$]*\$)")

_ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
}


def escape_plain(text: str) -> str:
    """转义纯文本；反斜杠先占位，避免后续替换再次命中。"""
    out = text.replace("\\", "\x00")
    for char, rep in _ESCAPES.items():
        if char == "\\":
            continue
        out = out.replace(char, rep)
    return out.replace("\x00", _ESCAPES["\\"])


def latex_text(text: str | None) -> str:
    """保留 $...$ 数学片段原样，其余文本转义。"""
    if not text:
        return ""
    parts = MATH_RE.split(text.strip())
    chunks = []
    for index, part in enumerate(parts):
        chunks.append(part if index % 2 else escape_plain(part))
    return "".join(chunks).replace("\r\n", "\n")


def tectonic_path() -> str | None:
    """定位 Tectonic 可执行文件：配置 → PATH → 默认安装目录。"""
    if settings.TECTONIC_PATH:
        candidate = Path(settings.TECTONIC_PATH)
        if candidate.is_file():
            return str(candidate)
    found = shutil.which("tectonic") or shutil.which("tectonic.exe")
    if found:
        return found
    for path in (
        Path.home() / "AppData" / "Local" / "tectonic" / "tectonic.exe",
        Path("/usr/local/bin/tectonic"),
        Path("/usr/bin/tectonic"),
    ):
        if path.is_file():
            return str(path)
    return None


def _svg_size(svg: Path) -> tuple[int, int]:
    """从 SVG 头读取宽高（毫米/像素都按像素处理，足够截图定位）。"""
    head = svg.read_text(encoding="utf-8", errors="ignore")[:2000]
    width = re.search(r'width="([\d.]+)', head)
    height = re.search(r'height="([\d.]+)', head)
    w = int(float(width.group(1))) if width else 600
    h = int(float(height.group(1))) if height else 400
    return max(120, min(w, 2400)), max(90, min(h, 2400))


def _browser() -> str | None:
    if settings.CHROMIUM_PATH and Path(settings.CHROMIUM_PATH).is_file():
        return settings.CHROMIUM_PATH
    for path in (
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe"),
    ):
        if path.is_file():
            return str(path)
    return shutil.which("msedge") or shutil.which("chrome")


def figure_png(url: str) -> Path | None:
    """把配图转成 PNG（位图直接用，SVG 用无头浏览器截图并缓存）。"""
    rel = url.split("/static/")[-1]
    source = STATIC_DIR / rel
    if not source.is_file():
        return None
    if source.suffix.lower() in {".png", ".jpg", ".jpeg"}:
        return source

    PNG_CACHE.mkdir(parents=True, exist_ok=True)
    target = PNG_CACHE / (rel.replace("/", "_") + ".png")
    if target.is_file() and target.stat().st_mtime >= source.stat().st_mtime:
        return target

    browser = _browser()
    if browser is None:
        return None
    width, height = _svg_size(source)
    scale = 2
    wrapper = target.with_suffix(".html")
    wrapper.write_text(
        "<!doctype html><html><head><meta charset='utf-8'><style>"
        "html,body{margin:0;padding:0;background:#fff;overflow:hidden}"
        f"img{{display:block;width:{width}px;height:{height}px}}"
        "</style></head><body>"
        f"<img src='{source.as_uri()}'>"
        "</body></html>",
        encoding="utf-8",
    )
    with tempfile.TemporaryDirectory() as profile:
        subprocess.run(
            [
                browser,
                "--headless=new",
                "--disable-gpu",
                "--hide-scrollbars",
                f"--user-data-dir={profile}",
                f"--window-size={width},{height}",
                f"--force-device-scale-factor={scale}",
                "--virtual-time-budget=6000",
                f"--screenshot={target}",
                wrapper.as_uri(),
            ],
            check=False,
            capture_output=True,
            timeout=120,
        )
    wrapper.unlink(missing_ok=True)
    return target if target.is_file() and target.stat().st_size > 0 else None


def _figures_by_question(db: Session, paper: Paper) -> dict[int, list[str]]:
    ids = [item.question_id for item in paper.items]
    if not ids:
        return {}
    rows = db.execute(
        select(QuestionFigure)
        .where(QuestionFigure.question_id.in_(ids))
        .order_by(QuestionFigure.question_id, QuestionFigure.sort_order, QuestionFigure.id)
    ).scalars()
    result: dict[int, list[str]] = {}
    for row in rows:
        result.setdefault(row.question_id, []).append(row.url)
    return result


def _section_groups(paper: Paper) -> list[tuple[int, str, list]]:
    """按题型归组，保持试卷原顺序（同一题型连续出现才算一段）。"""
    groups: list[tuple[int, str, list]] = []
    for item in paper.items:
        qtype = item.question.question_type
        if groups and groups[-1][0] == qtype:
            groups[-1][2].append(item)
        else:
            groups.append((qtype, SECTION_TITLES.get(qtype, "解答题"), [item]))
    return groups


def build_latex(
    db: Session,
    paper: Paper,
    version: str = "question",
    figure_prefix: str = "figures/",
) -> tuple[str, dict[str, Path]]:
    """生成 LaTeX 源码，同时返回需要随源码一起提供的配图文件。"""
    figures = _figures_by_question(db, paper)
    assets: dict[str, Path] = {}
    figure_counter = 0
    number = 0
    body: list[str] = []

    for _, title, items in _section_groups(paper):
        total = sum(float(item.score or 0) for item in items)
        body.append(
            r"\section*{%s（共 %d 题，共 %g 分）}" % (title, len(items), round(total, 1))
        )
        for item in items:
            number += 1
            question = item.question
            stem = (question.stem or "").strip()
            if figures.get(question.id):
                stem = re.sub(r"\s*（配图见原卷）\s*$", "", stem)

            # 题干、选项、配图放进同一个 minipage：既保证每题独立成段，
            # 也避免配图被拆到下一页而与题干分离
            lines = [r"\par", r"\noindent\begin{minipage}{\textwidth}",
                     r"\noindent\textbf{%d.} %s" % (number, latex_text(stem))]
            if question.options:
                lines.append(r"\begin{enumerate}[label=\Alph*.,leftmargin=2em,itemsep=1pt]")
                for option in question.options:
                    lines.append(r"\item " + latex_text(str(option.get("text", ""))))
                lines.append(r"\end{enumerate}")

            for url in figures.get(question.id) or []:
                png = figure_png(url)
                if png is None:
                    continue
                figure_counter += 1
                name = f"fig{figure_counter:03d}.png"
                assets[figure_prefix + name] = png
                width = 0.36 if len(figures[question.id]) > 1 else 0.46
                lines.append(
                    r"\begin{center}\includegraphics[width=%.2f\textwidth]{%s}\end{center}"
                    % (width, figure_prefix + name)
                )
            lines.append(r"\end{minipage}")

            if version in ("answer", "analysis"):
                lines.append(r"\par\noindent\textbf{【答案】}" + latex_text(question.answer))
            if version == "analysis":
                for label, value in (
                    ("分步解析", question.analysis),
                    ("板书过程", question.board_content),
                    ("答题技巧", question.tips),
                    ("易错提醒", question.pitfalls),
                    ("方法总结", question.summary),
                ):
                    if value:
                        lines.append(
                            r"\par\noindent\textbf{【%s】}%s" % (label, latex_text(value))
                        )
            if version == "question" and question.question_type in LONG_TYPES:
                lines.append(r"\vspace{52mm}")
            else:
                lines.append(r"\vspace{3mm}")
            body.append("\n\n".join(lines))

    subtitle = latex_text(paper.subtitle) if paper.subtitle else ""
    meta = [f"满分 {float(paper.total_score or 0):g} 分"]
    if paper.duration:
        meta.append(f"时间 {paper.duration} 分钟")

    header = [
        r"\documentclass[12pt]{ctexart}",
        r"\usepackage[a4paper,margin=2cm]{geometry}",
        r"\usepackage{amsmath,amssymb,graphicx,enumitem,xcolor,fancyhdr}",
        r"\usepackage{booktabs,array}",
        r"\pagestyle{fancy}\fancyhf{}",
        r"\fancyfoot[C]{第 \thepage\ 页}",
        r"\renewcommand{\headrulewidth}{0pt}",
        r"\setlength{\parindent}{0pt}",
        r"\setlength{\parskip}{2mm}",
        r"\begin{document}",
        r"\begin{center}",
        r"{\LARGE\bfseries %s}\\[2mm]" % latex_text(paper.title),
    ]
    if subtitle:
        header.append(r"{\large %s}\\[1mm]" % subtitle)
    header.append(r"{\small %s}" % "　".join(meta))
    header.append(r"\end{center}")
    header.append(
        r"\noindent 姓名：\underline{\hspace{4.5cm}}\quad 班级：\underline{\hspace{4cm}}"
        r"\quad 得分：\underline{\hspace{2.5cm}}\\[4mm]"
    )

    # 题目块之间必须留空行（段落分隔），否则下一题的 minipage 会接排到上一段文字右侧
    tex = "\n".join(header) + "\n" + "\n\n".join(body) + "\n" + r"\end{document}" + "\n"
    return tex, assets


def compile_latex(tex: str, assets: dict[str, Path], timeout: int = 900) -> bytes:
    """在临时目录里编译 PDF；Tectonic 首次运行会自动下载所需宏包。"""
    binary = tectonic_path()
    if binary is None:
        raise RuntimeError("未找到 Tectonic，请先安装或配置 APP_TECTONIC_PATH")
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        (workdir / "out").mkdir()
        (workdir / "main.tex").write_text(tex, encoding="utf-8")
        for name, source in assets.items():
            target = workdir / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
        proc = subprocess.run(
            [binary, "-X", "compile", "main.tex", "--outdir", "out", "--keep-logs"],
            cwd=workdir,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="ignore",
            timeout=timeout,
        )
        pdf = workdir / "out" / "main.pdf"
        if proc.returncode != 0 or not pdf.is_file():
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            tail = " / ".join(detail[-6:]) if detail else "无输出"
            raise RuntimeError(f"Tectonic 编译失败（退出码 {proc.returncode}）：{tail}")
        return pdf.read_bytes()
