"""用上游原始位图补齐无法用 TikZJax 渲染的题目配图。

部分配图的 TikZ 依赖 pgfplots 自定义宏或直接引用位图，渲染会失败，题干只能显示
“（配图见原卷）”。上游仓库同时提供原始位图（`img/<年份>/<卷别>/*.png`），本脚本
按题号取回原图放入 `backend/app/static/figures/`，登记 `question_figure` 并去掉提示。

选项本身是图片的题目（`\\choicetexfigure`）没有题干配图路径，脚本会把四个选项
图拼成一张带 A/B/C/D 标注的 SVG（2×2），作为该题配图。

用法：
    python scripts/import_bitmap_figures.py --repo /tmp/compilation            # 只统计
    python scripts/import_bitmap_figures.py --repo /tmp/compilation --apply    # 写库并复制文件
"""

from __future__ import annotations

import argparse
import base64
import re
import shutil
import struct
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

NOTE = "（配图见原卷）"
EXT_CANDIDATES = (".png", ".jpg", ".jpeg", ".svg")
LETTERS = "ABCDE"
LABEL_HEIGHT = 32


def resolve_upstream(repo: Path, raw_path: str) -> Path | None:
    """img_repaint/2019/xxx/q1_fig1.tex -> img/2019/xxx/q1_fig1.png"""
    path = Path(raw_path.strip())
    parent = path.parent
    if parent.parts and parent.parts[0] == "img_repaint":
        parent = Path(*parent.parts[1:])
    for ext in EXT_CANDIDATES:
        candidate = repo / "img" / parent / f"{path.stem}{ext}"
        if candidate.exists():
            return candidate
    return None


def image_size(path: Path) -> tuple[int, int]:
    """读取 PNG 宽高；其他格式给一个保守的默认值。"""
    with path.open("rb") as handle:
        head = handle.read(24)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", head[16:24])
    return 640, 360


def option_figure_svg(files: list[Path]) -> str:
    """把选项图拼成两列网格，并在左上角标注 A/B/C/D/E（早年卷有五个选项）。"""
    files = files[:5]
    cell_w, cell_h = 480, 330
    rows = max(1, (len(files) + 1) // 2)
    width, height = cell_w * 2, cell_h * rows
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        f'<rect width="{width}" height="{height}" fill="#fff"/>',
    ]
    for index, file in enumerate(files):
        col, row = index % 2, index // 2
        source_w, source_h = image_size(file)
        max_w, max_h = cell_w - 48, cell_h - LABEL_HEIGHT - 24
        scale = min(max_w / source_w, max_h / source_h)
        draw_w, draw_h = source_w * scale, source_h * scale
        x = col * cell_w + (cell_w - draw_w) / 2
        y = row * cell_h + LABEL_HEIGHT + (cell_h - LABEL_HEIGHT - draw_h) / 2
        mime = "image/png" if file.suffix.lower() == ".png" else "image/jpeg"
        data = base64.b64encode(file.read_bytes()).decode("ascii")
        parts.append(
            f'<text x="{col * cell_w + 18}" y="{row * cell_h + 24}" '
            f'font-family="Times New Roman, Songti SC, serif" font-size="22" '
            f'font-weight="bold">{LETTERS[index]}.</text>'
        )
        parts.append(
            f'<image x="{x:.1f}" y="{y:.1f}" width="{draw_w:.1f}" height="{draw_h:.1f}" '
            f'href="data:{mime};base64,{data}"/>'
        )
    parts.append("</svg>")
    return "\n".join(parts)


def strip_note(stem: str) -> str:
    text = stem.replace("{$" + NOTE + "$}", " ")
    text = text.replace(NOTE, " ")
    text = re.sub(r"[ \t]{2,}", " ", text)
    return text.strip()


def load_parsed(repo: Path) -> dict[str, dict]:
    from import_gaokao_compilation import parse_paper

    stats = {"files": 0, "parsed": 0, "figures": 0, "no_answer": 0}
    records: dict[str, dict] = {}
    for year_dir in sorted((repo / "content").iterdir()):
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        for tex in sorted(year_dir.glob("*.tex")):
            for record in parse_paper(tex, int(year_dir.name), stats):
                records[record["code"]] = record
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="用上游原始位图补齐题目配图")
    parser.add_argument("--repo", required=True, help="Gaokao-Math-Problems-Compilation 仓库路径")
    parser.add_argument("--apply", action="store_true", help="复制文件并写库（默认只统计）")
    args = parser.parse_args()

    repo = Path(args.repo)
    figures_dir = BACKEND_DIR / "app" / "static" / "figures"

    import app.models  # noqa: F401
    import app.models.associations  # noqa: F401
    from sqlalchemy import select  # noqa: E402

    from app.db.base import SessionLocal  # noqa: E402
    from app.models.question import Question, QuestionFigure  # noqa: E402

    records = load_parsed(repo)
    counters = {"plain": 0, "options": 0, "added": 0, "cleaned": 0}
    unresolved: list[tuple[str, str]] = []

    with SessionLocal() as db:
        # 现有配图数量（按题目），用于识别完全缺图与多图部分缺图
        counts: dict[int, int] = {}
        for row in db.execute(select(QuestionFigure.question_id)).all():
            counts[row[0]] = counts.get(row[0], 0) + 1

        questions = []
        for question in db.execute(select(Question)).scalars():
            record = records.get(question.code)
            have = counts.get(question.id, 0)
            if record is None:
                if have == 0 and NOTE in (question.stem or ""):
                    unresolved.append((question.code, "源仓库无此题目"))
                continue
            has_note = NOTE in (question.stem or "")
            regular = record.get("figure_paths") or []
            option_count = len(record.get("option_figure_paths") or [])
            # 选项图题：题干里没有缺图提示，靠「选项文本为空 + 上游有选项图」识别
            blank_options = not question.options or all(
                not (str(option.get("text") or "").strip()) for option in question.options
            )
            if regular and have < len(regular):
                questions.append(question)          # 题干图全部或部分缺失
            elif not regular and option_count >= 2 and (has_note or blank_options):
                questions.append(question)          # 选项图题尚未生成拼图

        for question in questions:
            record = records.get(question.code)
            if record is None:
                unresolved.append((question.code, "源仓库无此题目"))
                continue

            rows = db.execute(
                select(QuestionFigure).where(QuestionFigure.question_id == question.id)
            ).scalars().all()
            existing = {figure.url for figure in rows}
            taken_orders = {figure.sort_order for figure in rows}
            added_urls: list[str] = []

            regular = [resolve_upstream(repo, p) for p in record.get("figure_paths") or []]
            regular = [path for path in regular if path is not None]
            option_files = [resolve_upstream(repo, p) for p in record.get("option_figure_paths") or []]
            option_files = [path for path in option_files if path is not None]

            if regular:
                single = len(regular) == 1
                for index, source in enumerate(regular, start=1):
                    suffix = "" if single else f"-{index}"
                    target = figures_dir / str(question.year) / f"{question.code}{suffix}{source.suffix.lower()}"
                    url = f"/static/figures/{question.year}/{target.name}"
                    # 该序号已有配图（可能是已渲染的 SVG）就不重复补同位置的 PNG
                    if index in taken_orders or url in existing:
                        continue
                    if args.apply:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copyfile(source, target)
                        db.add(
                            QuestionFigure(
                                question_id=question.id,
                                sort_order=index,
                                url=url,
                                source_path=str(source.relative_to(repo)).replace("\\", "/"),
                            )
                        )
                    added_urls.append(url)
            elif len(option_files) >= 2:
                target = figures_dir / str(question.year) / f"{question.code}-options.svg"
                url = f"/static/figures/{question.year}/{target.name}"
                if url not in existing:
                    if args.apply:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_text(option_figure_svg(option_files), encoding="utf-8")
                        db.add(
                            QuestionFigure(
                                question_id=question.id,
                                sort_order=1,
                                url=url,
                                source_path=";".join(
                                    str(path.relative_to(repo)).replace("\\", "/") for path in option_files
                                )[:255],
                            )
                        )
                    added_urls.append(url)
            else:
                unresolved.append((question.code, "上游无对应位图"))
                continue

            if added_urls:
                counters["plain" if regular else "options"] += 1
                counters["added"] += len(added_urls)
                if NOTE in question.stem:
                    question.stem = strip_note(question.stem)
                    counters["cleaned"] += 1

        if args.apply:
            db.commit()

    print(
        "补齐结果：普通配图题 {plain}，选项图题 {options}，新增图片 {added} 张，"
        "清理提示 {cleaned} 道".format(**counters)
    )
    print("未能补齐：", len(unresolved))
    for code, reason in unresolved:
        print(" -", code, reason)
    print("已写库" if args.apply else "未写库（加 --apply 生效）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
