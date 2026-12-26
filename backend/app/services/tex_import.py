"""LaTeX 题目文本解析：把一段试卷源码解析成多条题目草稿。

逻辑来源：scripts/import_gaokaomath.py（`\\parthead`/`\\qn` 大题结构、参考答案章节切分）
         scripts/import_gaokao_compilation.py（`problem`/`answer`/`solution` 环境、
         `\\choices` 选项与 LaTeX 清洗规则）
两份脚本是面向整仓试卷的批处理，这里把其中的解析与清洗函数抽出来，改成
「输入一段文本 → 输出若干条题目草稿」的可复用形式，供在线导入接口调用；
草稿只解析不入库，是否写库由调用方决定。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

# ---------- 正则与常量 ----------

TOKEN_RE = re.compile(r"\\(parthead|qn|cqn|subqn)\{")
MATH_RE = re.compile(r"(\$\$.*?\$\$|\$[^$]*\$|\\\[.*?\\\]|\\\(.*?\\\))", re.S)
FIGURE_RE = re.compile(r"\\texfigure(?:\[[^\]]*\])?\{[^}]*\}")
# 题干里以命令形式给出的答案：\answer{B}
INLINE_ANSWER_RE = re.compile(r"\\answer\s*\{([^{}]*)\}")
# 行内选项标记，如 （A）(B)
INLINE_OPTION_RE = re.compile(r"[（(]\s*([A-F])\s*[)）]")
YEAR_RE = re.compile(r"(19\d{2}|20\d{2})")

FIGURE_NOTE = "（配图见原卷）"

TYPE_BY_SECTION = {
    "单选题": 1,
    "选择题": 1,
    "单选": 1,
    "多选题": 2,
    "多选": 2,
    "填空题": 3,
    "填空": 3,
    "解答题": 4,
    "解答": 4,
    "计算题": 4,
    "证明题": 5,
    "证明": 5,
    "应用题": 6,
}


class TexImportError(ValueError):
    """整段文本无法解析（格式不支持或没解析出题目）。"""


# ---------- LaTeX 读取与切分（来源：scripts/import_gaokaomath.py） ----------


def read_brace(text: str, start: int) -> tuple[str, int]:
    """从 start（左花括号之后）读取平衡的内容，返回 (内容, 结束位置)。"""
    depth = 1
    i = start
    while i < len(text):
        ch = text[i]
        if ch == "\\":
            i += 2
            continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i], i + 1
        i += 1
    return text[start:], len(text)


def strip_group_chain(s: str, start: int) -> int:
    """从 start 起吃掉连续的 [可选参数] 与 {必选参数}，返回结束位置。"""
    i = start
    n = len(s)
    while i < n:
        while i < n and s[i] in " \t\r\n":
            i += 1
        if i >= n or s[i] not in "[{":
            break
        depth = 0
        while i < n:
            ch = s[i]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    i += 1
                    break
            elif ch == "]" and depth == 0:
                i += 1
                break
            i += 1
    return i


def scan_tokens(text: str) -> list[tuple[str, str, int, int]]:
    """扫描 parthead / qn / cqn / subqn 标记，返回 (类型, 内容, 起点, 终点)。"""
    out: list[tuple[str, str, int, int]] = []
    pos = 0
    while True:
        m = TOKEN_RE.search(text, pos)
        if not m:
            break
        content, end = read_brace(text, m.end())
        out.append((m.group(1), content.strip(), m.start(), end))
        pos = end
    return out


def split_answer_section(body: str) -> tuple[str, str] | None:
    """按“参考简答 / 参考答案 / 解答”标题切分出题目区与答案区。"""
    pattern = re.compile(
        r"\\clearpage\s*\{\\centering[^\n]*(?:参考简答|参考答案|参考解答|解答|答案)[^\n]*?\}"
    )
    m = pattern.search(body)
    if not m:
        return None
    return body[: m.start()], body[m.end() :]


@dataclass
class Unit:
    label: str
    body: str = ""


@dataclass
class Part:
    title: str
    body: str = ""
    units: list[Unit] = field(default_factory=list)


def parse_parts(text: str) -> list[Part]:
    """按 parthead / qn 标记把文本拆成「大题 + 小题」。"""
    parts: list[Part] = []
    cur_part: Part | None = None
    cur_unit: Unit | None = None
    last_end = 0

    def append_text(chunk: str) -> None:
        if cur_unit is not None:
            cur_unit.body += chunk
        elif cur_part is not None:
            cur_part.body += chunk

    for kind, content, start, end in scan_tokens(text):
        append_text(text[last_end:start])
        last_end = end
        if kind == "parthead":
            cur_part = Part(title=content)
            parts.append(cur_part)
            cur_unit = None
        elif cur_part is not None:
            cur_unit = Unit(label=content)
            cur_part.units.append(cur_unit)
    append_text(text[last_end:])
    return parts


def part_mode(part: Part) -> str:
    """判断大题内部的编号是「独立小题」还是「同一题的若干小问」。"""
    title = part.title
    if re.search(r"每小题|每题|小题各", title):
        return "split"
    has_group_score = bool(re.search(r"\d+\s*分|[五六]分", title))
    if part.units and not has_group_score:
        return "split"
    return "merge"


def normalize_parts(parts: list[Part], modes: list[str] | None = None) -> list[Part]:
    out: list[Part] = []
    for i, part in enumerate(parts):
        mode = modes[i] if modes and i < len(modes) else part_mode(part)
        if mode == "merge":
            merged = " ".join([part.body] + [f"{u.label} {u.body}" for u in part.units])
            out.append(Part(title=part.title, body=merged, units=[]))
        else:
            out.append(part)
    return out


def parse_score(title: str) -> tuple[float | None, bool]:
    """返回 (分值, 是否为每小题分值)。"""
    nums = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)\s*分", title)]
    if not nums:
        return None, False
    per_item = bool(re.search(r"每小题|每题", title))
    return nums[0], per_item


def flat_units(text: str) -> list[str]:
    """答案区没有 parthead 时，把连续的 \\qn 片段按顺序拆成正文列表。"""
    tokens = scan_tokens(text)
    if not tokens:
        return []
    bodies: list[str] = []
    for i, (_, _, _, end) in enumerate(tokens):
        stop = tokens[i + 1][2] if i + 1 < len(tokens) else len(text)
        bodies.append(text[end:stop].strip())
    return bodies


# ---------- 结构预处理与清洗（来源：scripts/import_gaokao_compilation.py） ----------

TABULAR_ENVS = ("tabular", "tabularx")
# 纯排版用途的环境，直接拆掉标签，保留里面的内容
LAYOUT_ENV_RE = re.compile(
    r"\\(?:begin|end)\s*\{(?:center|flushleft|flushright|quote|quotation|minipage|"
    r"multicols|table|figure|tcolorbox|small|footnotesize|large|Large)\}"
)
# 上游模板的行间公式宏，等价于 \[ ... \]
EXAMDISPLAY_CASES_RE = re.compile(
    r"\\examdisplaycases(?:\s*\[[^\]]*\])?\s*\{([^{}]*)\}\s*\{((?:[^{}]|\{[^{}]*\})*)\}", re.S
)
EXAMDISPLAY_ALIGNED_RE = re.compile(
    r"\\examdisplayaligned(?:\s*\[[^\]]*\])?\s*\{((?:[^{}]|\{[^{}]*\})*)\}", re.S
)
EXAMDISPLAY_ARRAY_RE = re.compile(
    r"\\examdisplayarray\s*\{([^{}]*)\}\s*\{([^{}]*)\}\s*"
    r"\{((?:[^{}]|\{[^{}]*\})*)\}\s*\{([^{}]*)\}",
    re.S,
)

CIRCLED_NUM = {str(i): chr(0x2460 + i - 1) for i in range(1, 21)}

DROP = (
    "par", "noindent", "indent", "clearpage", "newpage", "medskip", "smallskip", "bigskip",
    "vfill", "hfill", "centering", "selectfont", "normalfont", "rmfamily", "bfseries",
    "itshape", "large", "Large", "small", "footnotesize", "refstepcounter", "relax",
    "raggedright", "raggedleft", "leavevmode",
)

FIG_GROUP_MACROS = [
    "examfiguregroup",
    "texinclude",
    "bitmapfigure",
    "bitmapinsertcaption",
    "bitmapinsertfigure",
    "bitmapinsert",
    # 位图插图的版式声明：\FigureLayoutDeclare{路径}{宽度}{裁切框}
    "FigureLayoutDeclare",
]
MAKEBOX_RE = re.compile(r"\\makebox\s*(?:\[[^\]]*\])*\s*\{((?:[^{}]|\{[^{}]*\})*)\}")
MULTICELL_RE = re.compile(
    r"\\(?:multicolumn|multirow)\s*\{[^{}]*\}\s*(?:\[[^\]]*\])?\s*\{[^{}]*\}\s*"
    r"\{((?:[^{}]|\{[^{}]*\})*)\}"
)


def convert_lists(text: str) -> str:
    """把 enumerate / itemize / circlelist 环境转成带编号的连续文本。"""

    def repl(m: re.Match) -> str:
        env, body = m.group(1), m.group(2)
        items = [seg.strip() for seg in re.split(r"\\item\b", body) if seg.strip()]
        if not items:
            return ""
        if env == "enumerate":
            return " ".join(f"（{i}）{item}" for i, item in enumerate(items, start=1))
        if env == "circlelist":
            return " ".join(
                f"{CIRCLED_NUM.get(str(i), f'（{i}）')} {item}" for i, item in enumerate(items, start=1)
            )
        return " ".join(f"• {item}" for item in items)

    return re.sub(
        r"\\begin\s*\{(enumerate|itemize|circlelist)\}(.*?)\\end\s*\{\1\}", repl, text, flags=re.S
    )


def replace_circled(m: re.Match) -> str:
    num = re.sub(r"\D", "", m.group(1))
    return "\\text{" + CIRCLED_NUM.get(num, f"（{num}）") + "}"


def clean_math(expr: str) -> str:
    """只做必要的宏替换，保留公式本身；行间公式统一转为行内 $...$。"""
    s = expr
    if s.startswith(("\\[", "$$", "\\(")):
        body = re.sub(r"\s+", " ", s[2:-2]).strip()
        s = f"${body}$"
    s = s.replace("\\symbfup", "\\mathbf")
    s = re.sub(r"(?<!\\)\\i(?![A-Za-z])", r"\\mathrm{i}", s)
    s = re.sub(r"(?<!\\)\\e(?![A-Za-z])", r"{\\mathrm{e}}", s)
    s = re.sub(r"(?<!\\)\\R(?![A-Za-z])", r"\\mathbf{R}", s)
    s = re.sub(r"(?<!\\)\\Z(?![A-Za-z])", r"\\mathbf{Z}", s)
    s = re.sub(r"(?<!\\)\\N(?![A-Za-z])", r"\\mathbb{N}", s)
    s = re.sub(r"(?<!\\)\\degree(?![A-Za-z])", r"^{\\circ}", s)
    s = re.sub(r"(?<!\\)\\bs(?![A-Za-z])\s*", r"\\boldsymbol ", s)
    s = re.sub(r"(?<!\\)\\myarc\{", r"\\overset{\\frown}{", s)
    s = s.replace("\\ticktext{", "\\text{")
    s = re.sub(r"\\choicetexfigure(?:\[[^\]]*\])?\{[^}]*\}", "（配图见原卷）", s)
    s = s.replace("\\paperwidth", " ")
    s = s.replace("\\begin{tabular}", "\\begin{array}").replace("\\end{tabular}", "\\end{array}")
    s = re.sub(r"(?<!\\)\\([abxnystwpqY])(?![A-Za-z])", r"\1", s)
    s = re.sub(r"\\fillinblank\s*(?:\{\})?", r"\\text{＿＿＿}", s)
    s = re.sub(r"\\circled(?:\[[^\]]*\])?\{([^{}]*)\}", replace_circled, s)
    s = re.sub(r"\\hspace\*?\{[^}]*\}", " ", s)
    s = re.sub(r"\\vspace\*?\{[^}]*\}", " ", s)
    s = re.sub(r"\\(?:label|tag)\{[^}]*\}", " ", s)
    s = s.replace("\\! ", " ").replace("\\!", "")
    # 清理上游排版残留
    s = re.sub(
        r"\{(?:enumerate|itemize|circlelist)\}|\\end\s*\{(?:enumerate|itemize|circlelist)\}",
        " ",
        s,
    )
    s = re.sub(r"\\+\s*$", "", s)
    return s


def clean_text(seg: str) -> str:
    """清理数学公式之外的排版命令。"""
    s = seg
    for env in ("center", "minipage", "tabular", "figure", "table", "tcolorbox", "multicols"):
        s = re.sub(
            rf"\\begin\{{{env}\}}(?:\[[^\]]*\])?(?:\{{[^}}]*\}})?.*?\\end\{{{env}\}}",
            " ",
            s,
            flags=re.S,
        )
    s = re.sub(r"\\hspace\*?\{[^}]*\}", " ", s)
    s = re.sub(r"\\vspace\*?\{[^}]*\}", " ", s)
    s = re.sub(r"\\(?:label|index|footnotemark)\{[^}]*\}", " ", s)
    s = re.sub(r"\\eqref\{[^}]*\}", "（式）", s)
    s = re.sub(r"\\ref\{[^}]*\}", "（图）", s)
    s = re.sub(r"\\footnote\{([^{}]*)\}", r"（\1）", s)
    s = re.sub(r"\\fillinblank\s*(?:\{\})?", "＿＿＿", s)
    for cmd in DROP:
        s = re.sub(rf"\\{cmd}\b", " ", s)
    s = s.replace("\\%", "%").replace("\\&", "&").replace("\\_", "_").replace("\\#", "#")
    s = s.replace("\\quad", " ").replace("\\qquad", " ")
    s = re.sub(r"\\[A-Za-z]+\s*", " ", s)
    s = s.replace("\\ ", " ").replace("~", " ")
    # 文本片段里的空花括号只可能来自未识别的排版命令，直接丢弃
    s = re.sub(r"\{\s*\}", " ", s)
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\s*\n\s*", " ", s)
    return s


def tabular_to_text(tex: str) -> str:
    """把表格压成「单元格｜单元格；下一行」的线性文本，保留全部数据。"""
    s = tex
    while True:
        env = next((e for e in TABULAR_ENVS if f"\\end{{{e}}}" in s), None)
        if env is None:
            return s
        end_tag = f"\\end{{{env}}}"
        begin_tag = f"\\begin{{{env}}}"
        end = s.find(end_tag)
        start = s.rfind(begin_tag, 0, end)
        if start < 0:
            return s
        i = strip_group_chain(s, start + len(begin_tag))
        body = s[i:end]
        rows = [
            row.strip()
            for row in re.split(r"\\\\\s*(?:\[[^\]]*\])?", body)
            if row.strip()
        ]
        lines = ["｜".join(cell.strip() for cell in row.split("&")) for row in rows]
        s = s[:start] + " （" + "；".join(lines) + "） " + s[end + len(end_tag) :]


def strip_macro_calls(tex: str, names: list[str]) -> str:
    """整段删除指定宏及其后续参数链（用于插图、位图题注这类无法转写的内容）。"""
    pattern = re.compile(r"\\(" + "|".join(names) + r")(?![A-Za-z])")
    out: list[str] = []
    pos = 0
    for m in pattern.finditer(tex):
        if m.start() < pos:
            continue
        out.append(tex[pos : m.start()])
        pos = strip_group_chain(tex, m.end())
    out.append(tex[pos:])
    return "".join(out)


def preprocess_structures(tex: str) -> str:
    """先按整块处理表格、行间公式等结构，避免被 $...$ 切分后留下碎片。"""
    s = tex
    s = strip_macro_calls(s, FIG_GROUP_MACROS)
    s = EXAMDISPLAY_CASES_RE.sub(
        lambda m: f"${m.group(1)}\\begin{{cases}}{m.group(2)}\\end{{cases}}$", s
    )
    s = EXAMDISPLAY_ALIGNED_RE.sub(
        lambda m: f"$\\begin{{aligned}}{m.group(1)}\\end{{aligned}}$", s
    )
    s = EXAMDISPLAY_ARRAY_RE.sub(
        lambda m: (
            f"${m.group(1)}\\begin{{array}}{{{m.group(2)}}}"
            f"{m.group(3)}\\end{{array}}{m.group(4)}$"
        ),
        s,
    )
    s = MAKEBOX_RE.sub(lambda m: m.group(1), s)
    s = MULTICELL_RE.sub(lambda m: m.group(1), s)
    s = tabular_to_text(s)
    s = LAYOUT_ENV_RE.sub(" ", s)
    s = re.sub(r"\\(?:setlength|addtolength|renewcommand|newcommand)\s*\{[^{}]*\}\s*\{[^{}]*\}", " ", s)
    # 排版参数赋值残留，如 parskip=0pt
    s = re.sub(
        r"\b(?:parindent|parskip|tabcolsep|arraystretch|fboxsep|fboxrule|"
        r"leftskip|rightskip|lineskip|lineskiplimit|topskip|baselineskip|"
        r"abovedisplayskip|belowdisplayskip|itemsep|parsep|topsep|partopsep|"
        r"brokenpenalty|clubpenalty|widowpenalty|displaywidowpenalty|"
        r"vbadness|hbadness|tolerance|emergencystretch|pretolerance|"
        r"hyphenpenalty|exhyphenpenalty)\b"
        r"\s*=\s*[-+]?[\d.]+\s*(?:pt|cm|mm|em|ex|bp|sp)?",
        " ",
        s,
    )
    s = re.sub(r"\\(?:tabcolsep|parindent|parskip)\b", " ", s)
    return s


def clean_latex(tex: str, with_figure_note: bool = True) -> tuple[str, bool]:
    """把 LaTeX 片段转成站点可渲染的纯文本 + $公式$，返回 (文本, 是否含配图)。"""
    has_figure = bool(FIGURE_RE.search(tex))
    s = FIGURE_RE.sub(" ", tex)
    s = preprocess_structures(s)
    s = convert_lists(s)

    pieces: list[str] = []
    for piece in MATH_RE.split(s):
        if piece.startswith(("$", "\\[", "\\(")):
            pieces.append(clean_math(piece))
        else:
            pieces.append(clean_text(piece))
    out = "".join(pieces)
    # 兜底：列表环境与位图声明若仍有残留（如未配对的 \begin{circlelist}），一并清掉
    out = re.sub(r"\s*\{(?:enumerate|itemize|circlelist)\}\s*", " ", out)
    out = re.sub(r"\s*\{img[^{}]*\}\s*", " ", out)
    out = re.sub(r"\s+([，。；：、？！）】」])", r"\1", out)
    out = re.sub(r"([（【「])\s+", r"\1", out)
    out = re.sub(r"\s{2,}", " ", out).strip(" ，,、")
    if has_figure and with_figure_note:
        out = f"{out} {FIGURE_NOTE}"
    return out, has_figure


# ---------- 题目结构 ----------


@dataclass
class QuestionDraft:
    """一条题目草稿：只在内存与 import_item.payload 中存在，确认后才写入题库。"""

    stem: str = ""
    options: list[dict] | None = None
    answer: str = ""
    analysis: str | None = None
    year: int | None = None
    paper: str | None = None
    region: str | None = None
    question_type: int = 1
    difficulty: int = 2
    score: float | None = None
    source: str | None = None
    # 题号：能从源里推出年份/卷别时生成，否则留空由接口按批次补 IMPORT-{id}-{序号}
    code: str | None = None
    # 提示信息（题型未识别、缺答案等），入库时写进条目的 message
    note: str | None = None
    # 解析失败原因；有值时该条目记为 error，不参与入库
    error: str | None = None

    def as_payload(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "stem": self.stem,
            "options": self.options,
            "answer": self.answer,
            "analysis": self.analysis,
            "year": self.year,
            "paper": self.paper,
            "region": self.region,
            "question_type": self.question_type,
            "difficulty": self.difficulty,
            "score": self.score,
            "source": self.source,
            "note": self.note,
        }


def extract_choices(stem: str) -> tuple[str, list[dict] | None]:
    """提取 \\choices{a}{b}{c}{d} 选项，返回 (剩余题干, 选项)。"""
    idx = stem.find("\\choices")
    if idx < 0:
        return stem, None
    options: list[dict] = []
    pos = idx + len("\\choices")
    keys = "ABCDEF"
    while len(options) < 6:
        while pos < len(stem) and stem[pos] in " \t\r\n":
            pos += 1
        if pos >= len(stem) or stem[pos] != "{":
            break
        content, pos = read_brace(stem, pos + 1)
        text, _ = clean_latex(content, with_figure_note=False)
        options.append({"key": keys[len(options)], "text": text})
    rest = stem[:idx] + " " + stem[pos:]
    return rest, options or None


def extract_inline_options(stem: str) -> tuple[str, list[dict] | None]:
    """抽取「（A）…（B）…」形式的行内选项；标记不连续时原样返回，避免误切题干。"""
    marks = list(INLINE_OPTION_RE.finditer(stem))
    if len(marks) < 2:
        return stem, None
    keys = [m.group(1) for m in marks]
    if keys[0] != "A" or keys != [chr(ord("A") + i) for i in range(len(keys))]:
        return stem, None
    options: list[dict] = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(stem)
        text = stem[m.end() : end].strip(" ，,、;；")
        options.append({"key": m.group(1), "text": text})
    return stem[: marks[0].start()].strip(), options


def scan_blocks(raw: str):
    """按顺序产出 ("section", 标题) / ("problem"/"answer"/"solution", 正文)。

    部分源文件把 answer / solution 环境嵌在 problem 环境内部，题干截到嵌套块的
    起始位置为止，让嵌套块随后单独产出，否则解析会把解析内容并进题干。
    """
    token = re.compile(r"\\(chapter)\{|\\(section)\{|\\begin\{(problem|answer|solution)\}")
    pos = 0
    while True:
        m = token.search(raw, pos)
        if not m:
            break
        if m.group(1) == "chapter":
            title, pos = read_brace(raw, m.end())
            yield "chapter", title
        elif m.group(2) == "section":
            title, pos = read_brace(raw, m.end())
            yield "section", title
        else:
            name = m.group(3)
            end_tag = f"\\end{{{name}}}"
            end = raw.find(end_tag, m.end())
            if end < 0:
                break
            body_end = end
            if name == "problem":
                nested = re.search(r"\\begin\{(?:answer|solution)\}", raw[m.end() : end])
                if nested:
                    body_end = m.end() + nested.start()
            yield name, raw[m.end() : body_end]
            pos = body_end


# ---------- 元信息（年份 / 试卷名） ----------


def _extract_title(tex: str) -> str:
    """取 \\chapter 或 \\title 作为试卷名；都没有则返回空串。"""
    for cmd in ("chapter", "title"):
        m = re.search(rf"\\{cmd}\*?\s*\{{", tex)
        if not m:
            continue
        title, _ = read_brace(tex, m.end())
        title = title.strip()
        if title:
            return title
    return ""


def _extract_paper(title: str, filename: str) -> tuple[int | None, str | None]:
    """从标题（或文件名）里取年份与试卷名。"""
    file_stem = re.sub(r"\.(?:tex|txt)$", "", (filename or "").strip(), flags=re.I)
    base = (title or file_stem).strip()
    year = None
    m = YEAR_RE.search(base) or YEAR_RE.search(file_stem)
    if m:
        year = int(m.group(1))
    paper = re.sub(r"^\d{4}\s*[年\-—_]?", "", base).strip()
    return year, (paper or None)


def _code_tag(paper: str | None) -> str:
    """题号里的卷别片段：去掉括号与空格，保留「卷」字（与库中已有题号一致）。"""
    if not paper:
        return "全国卷"
    tag = re.sub(r"[（）()\s]", "", paper)
    return (tag or "全国卷")[:20]


def _region_of(paper: str | None) -> str:
    if not paper:
        return "全国"
    return (re.sub(r"卷.*$", "", paper).strip() or "全国")[:32]


def _paper_of(paper: str | None) -> str | None:
    """试卷名字段长度上限 64。"""
    return paper[:64] if paper else None


# ---------- 题型推断 ----------


def _guess_type(section: str, has_options: bool) -> tuple[int, str | None]:
    """按所属大题标题判断题型；判断不出时默认单选并给出提示。"""
    for key, value in TYPE_BY_SECTION.items():
        if key in section:
            if value == 3 and has_options:
                return 1, None
            return value, None
    if has_options:
        return 1, None
    return 1, "题型未识别，默认按单选导入"


def _guess_type_from_stem(stem: str, has_options: bool) -> tuple[int, str | None]:
    """无大题标题时按题干特征猜题型；猜不出同样默认单选并提示。"""
    if has_options:
        return 1, None
    if re.search(r"求证|证明", stem):
        return 5, None
    if re.search(
        r"解方程|解不等式|解联立|化简|计算|求.{0,12}(值|解|方程|坐标|范围|面积|体积|度数|通项|极限)|讨论|作出|画",
        stem,
    ):
        return 4, None
    return 1, "题型未识别，默认按单选导入"


# ---------- 两种源格式的解析 ----------


def _parse_compilation(
    body: str, filename: str, year: int | None, paper: str | None
) -> list[QuestionDraft]:
    """解析 problem / answer / solution 环境（来源：scripts/import_gaokao_compilation.py）。"""
    chapter = ""
    section = ""
    current: dict | None = None
    raw_items: list[dict] = []

    for kind, content in scan_blocks(body):
        if kind == "chapter":
            chapter = content.strip()
            continue
        if kind == "section":
            section = content.strip()
            continue
        if kind == "problem":
            if current is not None:
                raw_items.append(current)
            inline_answers = INLINE_ANSWER_RE.findall(content)
            if inline_answers:
                content = INLINE_ANSWER_RE.sub(" ", content)
            current = {
                "raw_stem": content,
                "answer": " ".join(inline_answers),
                "analysis": "",
                "section": section,
            }
        elif current is not None and kind == "answer":
            current["answer"] = (current["answer"] + " " + content).strip()
        elif current is not None and kind == "solution":
            current["analysis"] = (current["analysis"] + " " + content).strip()
    if current is not None:
        raw_items.append(current)

    # \chapter 标题比文件名更可靠，能取到就覆盖
    if chapter:
        chapter_year, chapter_paper = _extract_paper(chapter, "")
        year = chapter_year or year
        paper = chapter_paper or paper

    source = f"在线导入 · {filename or 'pasted.tex'}"[:128]
    tag = _code_tag(paper)
    drafts: list[QuestionDraft] = []

    for index, item in enumerate(raw_items, start=1):
        stem_wo_choices, options = extract_choices(item["raw_stem"])
        stem, _ = clean_latex(stem_wo_choices)
        if len(stem) < 6:
            drafts.append(QuestionDraft(error=f"第 {index} 题题干为空或过短，已跳过"))
            continue

        answer, _ = clean_latex(item["answer"], with_figure_note=False)
        analysis, _ = clean_latex(item["analysis"], with_figure_note=False)
        notes: list[str] = []
        if not answer and not analysis:
            answer = "（原卷未附参考答案）"
            notes.append("原卷未附答案")
        elif not answer:
            answer = "见解析"

        question_type, type_note = _guess_type(item["section"], bool(options))
        if type_note:
            notes.append(type_note)

        difficulty = 2
        if len(analysis) > 300:
            difficulty = 3
        if len(analysis) > 700 or "压轴" in item["section"]:
            difficulty = 4

        drafts.append(
            QuestionDraft(
                stem=stem,
                options=options,
                answer=answer,
                analysis=analysis or None,
                year=year,
                paper=_paper_of(paper),
                region=_region_of(paper),
                question_type=question_type,
                difficulty=difficulty,
                source=source,
                code=f"{year}-{tag}-{index:02d}" if year else None,
                note="；".join(notes) or None,
            )
        )
    return drafts


def _parse_gaokaomath(
    body: str, filename: str, year: int | None, paper: str | None
) -> list[QuestionDraft]:
    """解析 parthead / qn 大题结构（来源：scripts/import_gaokaomath.py）。"""
    split = split_answer_section(body)
    has_answer_section = split is not None
    q_text, a_text = split if split is not None else (body, "")

    q_raw = parse_parts(q_text)
    modes = [part_mode(p) for p in q_raw]
    q_parts = normalize_parts(q_raw, modes)

    a_raw = parse_parts(a_text)
    a_parts = normalize_parts(a_raw, modes if len(a_raw) == len(q_raw) else None)
    # 答案区有时不重复 parthead：把 \qn 片段按顺序对到题目单元
    flat_answers = [] if a_parts else flat_units(a_text)

    source = f"在线导入 · {filename or 'pasted.tex'}"[:128]
    tag = _code_tag(paper)
    drafts: list[QuestionDraft] = []
    index = 0

    for p_idx, part in enumerate(q_parts):
        part_score, per_item = parse_score(part.title)
        units = part.units or [Unit(label="", body=part.body)]

        for u_idx, unit in enumerate(units):
            index += 1
            stem, _ = clean_latex(unit.body)
            if len(stem) < 6:
                drafts.append(QuestionDraft(error=f"第 {index} 题题干为空或过短，已跳过"))
                continue

            answer = ""
            if p_idx < len(a_parts):
                a_part = a_parts[p_idx]
                a_units = a_part.units or [Unit(label="", body=a_part.body)]
                if u_idx < len(a_units):
                    answer, _ = clean_latex(a_units[u_idx].body, with_figure_note=False)
            elif index - 1 < len(flat_answers):
                answer, _ = clean_latex(flat_answers[index - 1], with_figure_note=False)

            notes: list[str] = []
            if not answer:
                answer = "（原卷未附参考答案）"
                notes.append("未找到对应答案" if has_answer_section else "原文无参考答案章节")

            stem, options = extract_inline_options(stem)
            question_type, type_note = _guess_type_from_stem(stem, bool(options))
            if type_note:
                notes.append(type_note)

            score = part_score if part_score and (per_item or len(part.units) <= 1) else None
            difficulty = 2
            if part_score:
                if "附加" in part.title:
                    difficulty = 4
                elif part_score >= 15 and len(part.units) <= 1:
                    difficulty = 3
            elif p_idx > 0:
                difficulty = 3

            drafts.append(
                QuestionDraft(
                    stem=stem,
                    options=options,
                    answer=answer,
                    analysis=None,
                    year=year,
                    paper=_paper_of(paper),
                    region=_region_of(paper),
                    question_type=question_type,
                    difficulty=difficulty,
                    score=score,
                    source=source,
                    code=f"{year}-{tag}-{index:02d}" if year else None,
                    note="；".join(notes) or None,
                )
            )
    return drafts


def parse_tex(content: str, filename: str = "") -> list[QuestionDraft]:
    """解析一段 LaTeX 试卷文本，返回题目草稿（含解析失败的条目）。

    支持的两种源格式：
    - 真题汇编：`\\begin{problem}` / `answer` / `solution` 环境 + `\\choices` 选项；
    - gaokaomath：`\\parthead` / `\\qn` 大题标记 + 「参考简答」答案章节。
    整段文本都认不出来时抛 TexImportError。
    """
    if not content or not content.strip():
        raise TexImportError("文本内容为空")

    title = _extract_title(content)
    year, paper = _extract_paper(title, filename)

    body = content
    if "\\begin{document}" in content:
        body = content.split("\\begin{document}", 1)[1]
    # 尾部导言区（参考文献、\end{document} 等）不属于题目内容
    if "\\end{document}" in body:
        body = body.split("\\end{document}", 1)[0]

    if (
        "\\begin{problem}" in body
        or "\\begin{answer}" in body
        or "\\begin{solution}" in body
    ):
        drafts = _parse_compilation(body, filename, year, paper)
    elif "\\parthead" in body or re.search(r"\\c?qn\{", body):
        drafts = _parse_gaokaomath(body, filename, year, paper)
    else:
        raise TexImportError(
            "未识别到题目结构：需包含 problem/answer/solution 环境，或 parthead/qn 题号标记"
        )

    if not drafts:
        raise TexImportError("未解析出题目：请检查文本是否包含完整的题目环境")
    return drafts
