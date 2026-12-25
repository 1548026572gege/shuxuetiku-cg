"""从 deekur/gaokaomath 仓库导入高考真题。

仓库地址：https://github.com/deekur/gaokaomath
许可证：CC BY 4.0（署名 4.0 国际）
说明：仅导入同时包含“参考简答”章节的 LaTeX 试卷；扫描版 PDF 与现代天津卷
（无答案、依赖 tikz 图）不入库，避免内容不完整。导入时保留出处与授权信息。

用法：
    python scripts/import_gaokaomath.py --repo <仓库路径> --dry-run
    python scripts/import_gaokaomath.py --repo <仓库路径>
    python scripts/import_gaokaomath.py --repo <仓库路径> --replace
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO_URL = "https://github.com/deekur/gaokaomath"
ATTRIBUTION = f"gaokaomath 仓库 · CC BY 4.0 · {REPO_URL}"
FIGURE_NOTE = "（本题配图见原卷）"

TOKEN_RE = re.compile(r"\\(parthead|qn|cqn|subqn)\{")
MATH_RE = re.compile(r"(\$\$.*?\$\$|\$[^$]*\$|\\\[.*?\\\]|\\\(.*?\\\))", re.S)


# ---------- LaTeX 读取与切分 ----------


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
    score: float | None = None


@dataclass
class Part:
    title: str
    body: str = ""
    units: list[Unit] = field(default_factory=list)


def parse_parts(text: str) -> list[Part]:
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
    """判断大题内部的编号是“独立小题”还是“同一题的若干小问”。"""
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


# ---------- LaTeX 清理 ----------

DROP_COMMANDS = (
    "par", "noindent", "indent", "clearpage", "newpage", "centerline",
    "bigskip", "medskip", "smallskip", "vfill", "hfill", "pagestyle", "thispagestyle",
    "selectfont", "rmfamily", "sffamily", "ttfamily", "bfseries", "mdseries",
    "itshape", "slshape", "upshape", "normalfont", "small", "footnotesize",
    "large", "Large", "LARGE", "huge", "Huge", "normalsize", "centering",
    "SHSerifSB", "SHSerifB", "SHSans", "QnBold", "sansline",
)


def strip_environments(s: str) -> str:
    """移除图、表、居中、minipage 等环境（含 tikz 可选参数）。"""
    for env in ("tikzpicture", "center", "minipage", "tabular", "figure", "table"):
        s = re.sub(
            rf"\\begin\{{{env}\}}(?:\[[^\]]*\])?(?:\{{[^}}]*\}})?.*?\\end\{{{env}\}}",
            " ",
            s,
            flags=re.S,
        )
    s = re.sub(r"\\includegraphics(?:\[[^\]]*\])?\{[^}]*\}", " ", s)
    return s


def clean_text_segment(seg: str) -> str:
    """清理数学公式之外的排版命令。"""
    s = strip_environments(seg)
    s = re.sub(r"\\hspace\*?\{[^}]*\}", " ", s)
    s = re.sub(r"\\vspace\*?\{[^}]*\}", " ", s)
    s = re.sub(r"\\kern\s*-?[\d.]+\w*", " ", s)
    s = re.sub(r"\\linespread\{[^}]*\}", " ", s)
    s = re.sub(r"\\fontsize\{[^}]*\}\{[^}]*\}", " ", s)
    s = re.sub(r"\\enlargethispage\{[^}]*\}", " ", s)
    s = re.sub(r"\\CJKfamily\{[^}]*\}", " ", s)
    s = re.sub(r"\\makebox\[[^\]]*\]\[[^\]]*\]\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\makebox\[[^\]]*\]\{([^{}]*)\}", r"\1", s)
    s = re.sub(r"\\underline\{\\hspace\{[^}]*\}\}", "＿＿＿", s)
    s = re.sub(r"\\blank", "＿＿＿", s)
    s = re.sub(r"\\textbullet", "•", s)
    for cmd in DROP_COMMANDS:
        s = re.sub(rf"\\{cmd}\b", " ", s)
    s = s.replace("\\%", "%").replace("\\&", "&")
    s = re.sub(r"\\[A-Za-z]+\s*", " ", s)
    s = s.replace("\\ ", " ").replace("~", " ")
    s = re.sub(r"[ \t\r\f\v]+", " ", s)
    s = re.sub(r"\s*\n\s*", " ", s)
    return s


def clean_math_segment(seg: str) -> str:
    """只做必要的宏替换，保留公式本身；行间公式统一转为行内 $...$。"""
    if seg.startswith("\\[") or seg.startswith("$$"):
        inner = seg[2:-2].strip()
        inner = re.sub(r"\s+", " ", inner)
        seg = f"${inner}$"
    elif seg.startswith("\\("):
        inner = seg[2:-2].strip()
        inner = re.sub(r"\s+", " ", inner)
        seg = f"${inner}$"
    seg = seg.replace("\\symbfup", "\\mathbf")
    seg = re.sub(r"\\(?:operatorname|mathrm)\{tg\}", r"\\tan", seg)
    seg = re.sub(r"\\tg\b", r"\\tan", seg)
    seg = re.sub(r"\\ctg\b", r"\\cot", seg)
    return seg


def clean_latex(tex: str, with_figure_note: bool = True) -> tuple[str, bool]:
    """把 LaTeX 片段转成站点可渲染的纯文本 + $公式$，返回 (文本, 是否含配图)。"""
    has_figure = bool(re.search(r"\\begin\{tikzpicture\}|\\includegraphics", tex))
    # 先整体移除图表环境，避免 tikz 内部的 $公式$ 干扰分段
    tex = strip_environments(tex)

    # 行间公式内含 $...$（如 \text{（$x$为任意值）}）时先占位，避免被行内规则截断
    displays: list[str] = []

    def keep_display(m: re.Match) -> str:
        inner = re.sub(r"\s+", " ", m.group(1)).strip().replace("$", "")
        displays.append(f"${inner}$")
        return f"\x00{len(displays) - 1}\x00"

    tex = re.sub(r"\\\[(.*?)\\\]", keep_display, tex, flags=re.S)

    pieces: list[str] = []
    for piece in MATH_RE.split(tex):
        if piece.startswith(("$", "\\[", "\\(")):
            pieces.append(clean_math_segment(piece))
        else:
            pieces.append(clean_text_segment(piece))
    s = "".join(pieces)
    s = re.sub(r"\x00(\d+)\x00", lambda m: displays[int(m.group(1))], s)

    s = re.sub(r"\s+([，。；：、？！）】」])", r"\1", s)
    s = re.sub(r"([（【「])\s+", r"\1", s)
    s = re.sub(r"\s{2,}", " ", s).strip()
    s = s.strip(" ，,、")
    if has_figure and with_figure_note:
        s = f"{s} {FIGURE_NOTE}"
    return s, has_figure


# ---------- 题目组装 ----------


def guess_type(stem: str) -> int:
    if "（A）" in stem or "(A)" in stem:
        return 1
    if re.search(r"求证|证明", stem):
        return 5
    if re.search(r"解方程|解不等式|解联立|化简|计算|求.{0,12}(值|解|方程|坐标|范围|面积|体积|度数|通项|极限)|讨论|作出|画", stem):
        return 4
    return 3


def parse_score(title: str) -> tuple[float | None, bool]:
    """返回 (分值, 是否为每小题分值)。"""
    nums = [float(n) for n in re.findall(r"(\d+(?:\.\d+)?)\s*分", title)]
    if not nums:
        return None, False
    per_item = bool(re.search(r"每小题|每题", title))
    return nums[0], per_item


def build_questions(tex_path: Path, year: int, stats: dict) -> list[dict]:
    raw = tex_path.read_text(encoding="utf-8", errors="ignore")
    if "\\begin{document}" not in raw:
        return []
    body = raw.split("\\begin{document}", 1)[1]
    split = split_answer_section(body)
    if split is None:
        stats["skipped_no_answer"] += 1
        return []
    q_text, a_text = split

    q_raw = parse_parts(q_text)
    modes = [part_mode(p) for p in q_raw]
    q_parts = normalize_parts(q_raw, modes)

    a_raw = parse_parts(a_text)
    a_parts = normalize_parts(a_raw, modes if len(a_raw) == len(q_raw) else None)

    records: list[dict] = []
    index = 0

    for p_idx, part in enumerate(q_parts):
        part_score, per_item = parse_score(part.title)
        units = part.units or [Unit(label="", body=part.body)]

        for u_idx, unit in enumerate(units):
            stem, has_figure = clean_latex(unit.body)
            if len(stem) < 6:
                continue

            answer = ""
            if p_idx < len(a_parts):
                a_part = a_parts[p_idx]
                a_units = a_part.units or [Unit(label="", body=a_part.body)]
                if u_idx < len(a_units):
                    answer, _ = clean_latex(a_units[u_idx].body, with_figure_note=False)
            if not answer:
                stats["missing_answer"] += 1
                answer = "（原卷未附参考答案）"

            score = part_score if part_score and (per_item or len(part.units) <= 1) else None
            difficulty = 2
            if part_score:
                if "附加" in part.title:
                    difficulty = 4
                elif part_score >= 15 and len(part.units) <= 1:
                    difficulty = 3
            elif p_idx > 0:
                difficulty = 3

            index += 1
            records.append(
                {
                    "code": f"{year}-全国卷-{index:02d}",
                    "origin": "真题",
                    "stem": stem,
                    "answer": answer,
                    "question_type": guess_type(stem),
                    "difficulty": difficulty,
                    "year": year,
                    "paper": "全国卷",
                    "region": "全国",
                    "score": score,
                    "source": ATTRIBUTION,
                    "status": 2,
                    "has_figure": has_figure,
                }
            )
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="导入 gaokaomath 仓库高考真题")
    parser.add_argument("--repo", required=True, help="仓库本地路径（含 普通高考 目录）")
    parser.add_argument("--dry-run", action="store_true", help="只解析并打印样例，不写库")
    parser.add_argument("--replace", action="store_true", help="先删除已导入的同年份全国卷题目")
    parser.add_argument("--sample", type=int, default=2, help="每年打印的样例数量")
    args = parser.parse_args()

    root = Path(args.repo) / "普通高考"
    if not root.exists():
        print(f"未找到目录：{root}")
        return 1

    stats = {"files": 0, "parsed": 0, "skipped_no_answer": 0, "missing_answer": 0, "figures": 0}
    all_records: list[dict] = []

    for year_dir in sorted(root.iterdir()):
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        year = int(year_dir.name)
        for tex in sorted(year_dir.glob("*.tex")):
            stats["files"] += 1
            records = build_questions(tex, year, stats)
            if not records:
                print(f"[跳过] {tex.name}（无参考答案章节）")
                continue
            stats["parsed"] += len(records)
            stats["figures"] += sum(1 for r in records if r["has_figure"])
            print(f"[解析] {tex.parent.name}/{tex.name} -> {len(records)} 题")
            for rec in records[: args.sample]:
                print(f"    {rec['code']} {rec['stem'][:70]}")
                print(f"      答：{rec['answer'][:70]}")
            all_records.extend(records)

    print(
        f"\n总计：文件 {stats['files']}，解析题目 {stats['parsed']}，"
        f"含配图 {stats['figures']}，缺答案 {stats['missing_answer']}，"
        f"跳过无答案文件 {stats['skipped_no_answer']}"
    )

    if args.dry_run or not all_records:
        return 0

    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from sqlalchemy import delete, select  # noqa: E402

    from app.db.base import SessionLocal  # noqa: E402
    from app.models.question import Question  # noqa: E402
    import app.models  # noqa: E402,F401  注册全部模型，避免关系解析失败
    import app.models.associations  # noqa: E402,F401  注册关联表

    inserted = skipped = 0
    with SessionLocal() as db:
        if args.replace:
            years = {r["year"] for r in all_records}
            db.execute(delete(Question).where(Question.year.in_(years), Question.paper == "全国卷"))
            db.commit()
        for rec in all_records:
            rec = {k: v for k, v in rec.items() if k != "has_figure"}
            exists = db.scalar(select(Question.id).where(Question.code == rec["code"]))
            if exists:
                skipped += 1
                continue
            db.add(Question(**rec))
            inserted += 1
        db.commit()

    print(f"入库完成：新增 {inserted}，已存在跳过 {skipped}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
