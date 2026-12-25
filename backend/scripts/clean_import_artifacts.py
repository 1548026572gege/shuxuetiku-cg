"""清理真题导入时残留的排版标记。

残留类型：
1. `{circlelist}` / `{enumerate}` / `{itemize}`：列表环境标签被拆散后留下的空壳；
2. `{img/...}{宽度}{裁切框}`、`{img_repaint/...}`：位图插图的路径与版式参数；
3. `[natural]` 等图片选项排版参数。

带 `--repo` 时优先按题号从源仓库（Gaokao-Math-Problems-Compilation）重新解析，
可把 circlelist 还原成 ①②③④ 编号；源仓库里找不到的题目退回正则清理，
只删除标记、不还原编号。

用法：
    python scripts/clean_import_artifacts.py --repo <仓库路径>            # 只统计
    python scripts/clean_import_artifacts.py --repo <仓库路径> --apply    # 写库
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(BACKEND_DIR / "scripts"))

ARTIFACT = re.compile(
    r"\{img[^{}]*\}(?:\{[^{}]*\}){0,3}"
    r"|\{(?:circlelist|enumerate|itemize|center|figure|table|minipage|tabular|"
    r"solution|answer|problem|choices)\}"
    r"|\[natural\]"
)
EMPTY_BRACE = re.compile(r"\{\s*\}")


def clean_text(text: str | None) -> str | None:
    """正则兜底：删除标记与随之出现的空花括号，其余文字保持原样。"""
    if not text:
        return text
    s = ARTIFACT.sub(" ", text)
    s = EMPTY_BRACE.sub(" ", s)
    s = re.sub(r"[ \t]{2,}", " ", s)
    s = re.sub(r"\s+([，。；：、？！）】」])", r"\1", s)
    return s.strip()


def has_artifact(text: str | None) -> bool:
    return bool(text and ARTIFACT.search(text))


def load_parsed(repo: Path) -> dict[str, dict]:
    """按题号收集源仓库的重新解析结果。"""
    from import_gaokao_compilation import parse_paper

    stats = {"files": 0, "parsed": 0, "figures": 0, "no_answer": 0}
    records: dict[str, dict] = {}
    content = repo / "content"
    for year_dir in sorted(content.iterdir()):
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        for tex in sorted(year_dir.glob("*.tex")):
            for record in parse_paper(tex, int(year_dir.name), stats):
                records[record["code"]] = record
    return records


def main() -> int:
    parser = argparse.ArgumentParser(description="清理真题导入残留的排版标记")
    parser.add_argument("--repo", help="Gaokao-Math-Problems-Compilation 仓库路径（含 content 目录）")
    parser.add_argument("--apply", action="store_true", help="写回数据库（默认只统计）")
    args = parser.parse_args()

    import app.models  # noqa: F401
    import app.models.associations  # noqa: F401
    from sqlalchemy import select  # noqa: E402

    from app.db.base import SessionLocal  # noqa: E402
    from app.models.question import Question  # noqa: E402

    parsed = load_parsed(Path(args.repo)) if args.repo else {}
    print(f"源仓库解析题目：{len(parsed)}")

    counters = {"stem": 0, "answer": 0, "analysis": 0, "options": 0, "fallback": 0}
    samples: list[tuple[str, str, str, str]] = []

    with SessionLocal() as db:
        questions = db.execute(select(Question)).scalars().all()
        for question in questions:
            record = parsed.get(question.code)
            for field in ("stem", "answer", "analysis"):
                old = getattr(question, field)
                if not has_artifact(old):
                    continue
                new = (record or {}).get(field) if record else None
                if isinstance(new, str) and not has_artifact(new):
                    value = new
                else:
                    value = clean_text(old)
                    counters["fallback"] += 1
                if len(samples) < 5:
                    samples.append((question.code, field, old or "", value or ""))
                setattr(question, field, value)
                counters[field] += 1

            if has_artifact(str(question.options)):
                new_options = (record or {}).get("options")
                if new_options is not None and not has_artifact(str(new_options)):
                    question.options = new_options
                    counters["options"] += 1

        if args.apply:
            db.commit()

    print(
        "命中并清理：题干 {stem}，答案 {answer}，解析 {analysis}，选项 {options}；"
        "其中正则兜底 {fallback}".format(**counters)
    )
    print("样例：")
    for code, field, old, new in samples:
        print(f"- {code} [{field}]")
        print("  旧：", old[:160])
        print("  新：", new[:160])
    print("已写回数据库" if args.apply else "未写库（加 --apply 生效）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
