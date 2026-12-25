"""从 DxAThing/Gaokao-Math-Problems-Compilation 导入高考真题。

仓库地址：https://github.com/DxAThing/Gaokao-Math-Problems-Compilation
许可证：CC BY-SA 4.0（上游 deekur/gaokaomath 为 CC BY 4.0，需同时保留署名）
内容结构：content/<年份>/<卷别>.tex，使用 problem / answer / solution 环境与
         \\choices 选项、\\texfigure 题图（TikZ 矢量图，站点不渲染，转为文字提示）。

用法：
    python scripts/import_gaokao_compilation.py --repo <仓库路径> --dry-run
    python scripts/import_gaokao_compilation.py --repo <仓库路径>
    python scripts/import_gaokaomath.py 已导入的 1952—1965 卷不会被重复导入
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_gaokaomath import read_brace  # noqa: E402  复用花括号平衡读取

REPO_URL = "https://github.com/DxAThing/Gaokao-Math-Problems-Compilation"
ATTRIBUTION = f"Gaokao-Math-Problems-Compilation · CC BY-SA 4.0 · {REPO_URL}"
FIGURE_NOTE = "（配图见原卷）"

TYPE_BY_SECTION = {
    "单选题": 1, "选择题": 1, "单选": 1,
    "多选题": 2, "多选": 2,
    "填空题": 3, "填空": 3,
    "解答题": 4, "解答": 4, "计算题": 4,
    "证明题": 5, "证明": 5,
    "应用题": 6,
}

MATH_RE = re.compile(r"(\$\$.*?\$\$|\$[^$]*\$|\\\[.*?\\\]|\\\(.*?\\\))", re.S)
FIGURE_RE = re.compile(r"\\texfigure(?:\[[^\]]*\])?\{[^}]*\}")
TEXFIGURE_PATH_RE = re.compile(r"\\texfigure(?:\[[^\]]*\])?\{([^}]*)\}")
# 题干里以命令形式给出的答案：\answer{B}
INLINE_ANSWER_RE = re.compile(r"\\answer\s*\{([^{}]*)\}")


# ---------- 内容清理 ----------


def convert_lists(text: str) -> str:
    """把 enumerate / itemize 环境转成带编号的连续文本。"""

    def repl(m: re.Match) -> str:
        env, body = m.group(1), m.group(2)
        items = [seg.strip() for seg in re.split(r"\\item\b", body) if seg.strip()]
        if not items:
            return ""
        if env == "enumerate":
            return " ".join(f"（{i}）{item}" for i, item in enumerate(items, start=1))
        return " ".join(f"• {item}" for item in items)

    return re.sub(r"\\begin\s*\{(enumerate|itemize)\}(.*?)\\end\s*\{\1\}", repl, text, flags=re.S)


def clean_math(expr: str) -> str:
    s = expr
    if s.startswith(("\\[", "$$")) or s.startswith("\\("):
        body = s[2:-2] if s.startswith("\\[") or s.startswith("\\(") else s[2:-2]
        body = re.sub(r"\s+", " ", body).strip()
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
    s = re.sub(r"\{enumerate\}|\{itemize\}|\\end\s*\{(?:enumerate|itemize)\}", " ", s)
    s = re.sub(r"\\+\s*$", "", s)
    return s


CIRCLED_NUM = {str(i): chr(0x2460 + i - 1) for i in range(1, 21)}


def replace_circled(m: re.Match) -> str:
    num = re.sub(r"\D", "", m.group(1))
    return "\\text{" + CIRCLED_NUM.get(num, f"（{num}）") + "}"


DROP = (
    "par", "noindent", "indent", "clearpage", "newpage", "medskip", "smallskip", "bigskip",
    "vfill", "hfill", "centering", "selectfont", "normalfont", "rmfamily", "bfseries",
    "itshape", "large", "Large", "small", "footnotesize", "refstepcounter",
)


def clean_text(seg: str) -> str:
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
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\s*\n\s*", " ", s)
    return s


def clean_latex(tex: str, with_figure_note: bool = True) -> tuple[str, bool]:
    has_figure = bool(FIGURE_RE.search(tex))
    s = FIGURE_RE.sub(" ", tex)
    s = convert_lists(s)

    pieces: list[str] = []
    for piece in MATH_RE.split(s):
        if piece.startswith(("$", "\\[", "\\(")):
            pieces.append(clean_math(piece))
        else:
            pieces.append(clean_text(piece))
    out = "".join(pieces)
    out = re.sub(r"\s+([，。；：、？！）】」])", r"\1", out)
    out = re.sub(r"([（【「])\s+", r"\1", out)
    out = re.sub(r"\s{2,}", " ", out).strip(" ，,、")
    if has_figure and with_figure_note:
        out = f"{out} {FIGURE_NOTE}"
    return out, has_figure


# ---------- 结构解析 ----------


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


def guess_type(section: str, has_options: bool) -> int:
    for key, value in TYPE_BY_SECTION.items():
        if key in section:
            return value
    return 1 if has_options else 4


def parse_paper(path: Path, year: int, stats: dict) -> list[dict]:
    raw = path.read_text(encoding="utf-8", errors="ignore")
    chapter = ""
    section = ""
    current: dict | None = None
    out: list[dict] = []

    for kind, content in scan_blocks(raw):
        if kind == "chapter":
            chapter = content.strip()
            continue
        if kind == "section":
            section = content.strip()
            continue
        if kind == "problem":
            if current:
                out.append(current)
            body = content
            inline_answers = INLINE_ANSWER_RE.findall(body)
            if inline_answers:
                body = INLINE_ANSWER_RE.sub(" ", body)
            current = {
                "raw_stem": body,
                "answer": " ".join(inline_answers),
                "analysis": "",
                "section": section,
            }
        elif current is not None and kind == "answer":
            current["answer"] += (" " if current["answer"] else "") + content
        elif current is not None and kind == "solution":
            current["analysis"] += (" " if current["analysis"] else "") + content
    if current:
        out.append(current)

    title = chapter or f"{year}年试卷"
    paper = re.sub(r"^\d{4}年", "", title).strip() or title
    region = re.sub(r"卷.*$", "", paper).strip() or "全国"
    # 题目编号需在同一年内唯一：保留卷别括注（文/理/春等），去掉空格与括号
    code_tag = re.sub(r"[（）()\s]", "", re.sub(r"卷$", "", paper)) or "全国"
    records: list[dict] = []

    for idx, item in enumerate(out, start=1):
        stem_wo_choices, options = extract_choices(item["raw_stem"])
        stem, has_figure = clean_latex(stem_wo_choices)
        if len(stem) < 6:
            continue
        answer, _ = clean_latex(item["answer"], with_figure_note=False)
        analysis, _ = clean_latex(item["analysis"], with_figure_note=False)
        if not answer and not analysis:
            stats["no_answer"] += 1
            answer = "（原卷未附参考答案）"
        elif not answer:
            answer = "见解析"

        qtype = guess_type(item["section"], bool(options))
        if qtype == 3 and options:
            qtype = 1
        figure_paths: list[str] = []
        for path in TEXFIGURE_PATH_RE.findall(item["raw_stem"]):
            path = path.strip()
            if path and path not in figure_paths:
                figure_paths.append(path)
        difficulty = 2
        if len(analysis) > 300:
            difficulty = 3
        if len(analysis) > 700 or "压轴" in item["section"]:
            difficulty = 4
        if has_figure:
            stats["figures"] += 1

        records.append(
            {
                "code": f"{year}-{code_tag}-{idx:02d}",
                "origin": "真题",
                "stem": stem,
                "options": options,
                "answer": answer,
                "analysis": analysis or None,
                "question_type": qtype,
                "difficulty": difficulty,
                "year": year,
                "paper": paper[:64],
                "region": region[:32],
                "source": ATTRIBUTION,
                "status": 2,
                "figure_paths": figure_paths,
            }
        )
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="导入 Gaokao-Math-Problems-Compilation 试题")
    parser.add_argument("--repo", required=True, help="仓库本地路径（含 content 目录）")
    parser.add_argument("--from-year", type=int, default=1977, help="起始年份（默认 1977，避开已导入的 1952—1965）")
    parser.add_argument("--to-year", type=int, default=2100)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--replace", action="store_true", help="先删除本仓库来源的已有题目")
    parser.add_argument(
        "--update",
        action="store_true",
        help="按题号就地更新已有题目的题干/选项/答案/解析（不删除、不改变题目 id）",
    )
    parser.add_argument("--sample", type=int, default=1, help="每份试卷打印样例数")
    args = parser.parse_args()

    root = Path(args.repo) / "content"
    if not root.exists():
        print(f"未找到目录：{root}")
        return 1

    stats = {"files": 0, "parsed": 0, "figures": 0, "no_answer": 0}
    all_records: list[dict] = []
    seen_codes: set[str] = set()

    for year_dir in sorted(root.iterdir()):
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        year = int(year_dir.name)
        if year < args.from_year or year > args.to_year:
            continue
        for tex in sorted(year_dir.glob("*.tex")):
            stats["files"] += 1
            records = parse_paper(tex, year, stats)
            unique: list[dict] = []
            for rec in records:
                base = rec["code"]
                suffix = 1
                while rec["code"] in seen_codes:
                    suffix += 1
                    rec["code"] = f"{base}-{suffix}"
                seen_codes.add(rec["code"])
                unique.append(rec)
            stats["parsed"] += len(unique)
            if unique and args.sample:
                sample = unique[0]
                print(f"[解析] {tex.parent.name}/{tex.name} -> {len(unique)} 题  {sample['stem'][:50]}")
            all_records.extend(unique)

    print(
        f"\n总计：试卷 {stats['files']}，题目 {stats['parsed']}，"
        f"含配图 {stats['figures']}，无答案 {stats['no_answer']}"
    )
    if args.dry_run or not all_records:
        return 0

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sqlalchemy import delete, select  # noqa: E402

    import app.models  # noqa: E402,F401
    import app.models.associations  # noqa: E402,F401
    from app.db.base import SessionLocal  # noqa: E402
    from app.models.question import Question  # noqa: E402

    with SessionLocal() as db:
        if args.replace:
            db.execute(delete(Question).where(Question.source.like("%Gaokao-Math-Problems-Compilation%")))
            db.commit()
        years = sorted({r["year"] for r in all_records})
        existing = {
            q.code: q
            for q in db.scalars(
                select(Question).where(Question.source.like("%Gaokao-Math-Problems-Compilation%"))
            ).all()
        }
        inserted = skipped = updated = 0
        for rec in all_records:
            rec = {k: v for k, v in rec.items() if k != "figure_paths"}
            obj = existing.get(rec["code"])
            if obj is not None:
                if args.update:
                    for key in (
                        "stem",
                        "options",
                        "answer",
                        "analysis",
                        "question_type",
                        "difficulty",
                        "paper",
                        "region",
                    ):
                        setattr(obj, key, rec[key])
                    updated += 1
                    if updated % 1000 == 0:
                        db.commit()
                else:
                    skipped += 1
                continue
            db.add(Question(**rec))
            inserted += 1
            if inserted % 1000 == 0:
                db.commit()
        db.commit()

    print(
        f"入库完成：新增 {inserted}，已存在跳过 {skipped}，就地更新 {updated}，"
        f"年份 {years[0]}—{years[-1]}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
