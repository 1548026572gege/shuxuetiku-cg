"""把试题中的 TikZ 配图预渲染为 SVG 并登记到 question_figure 表。

依赖：tools/tikz 下安装 node-tikzjax（无需安装 TeX Live）
    npm install --prefix tools/tikz
    node backend/scripts/render_tikz.js  # 由本脚本自动调用

用法：
    python scripts/render_figures.py --repo <Compilation 仓库路径> --from-year 2024 --to-year 2024
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_gaokao_compilation import parse_paper  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
SVG_DIR = BACKEND_DIR / "app" / "static" / "figures"
RENDER_JS = Path(__file__).resolve().parent / "render_tikz.js"


def main() -> int:
    parser = argparse.ArgumentParser(description="预渲染题目 TikZ 配图")
    parser.add_argument("--repo", required=True, help="Gaokao-Math-Problems-Compilation 本地路径")
    parser.add_argument("--from-year", type=int, default=2024)
    parser.add_argument("--to-year", type=int, default=2024)
    parser.add_argument("--limit", type=int, default=0, help="限制渲染数量（调试用）")
    args = parser.parse_args()

    root = Path(args.repo)
    content = root / "content"
    if not content.exists():
        print(f"未找到目录：{content}")
        return 1

    stats = {"figures": 0, "no_answer": 0}
    jobs: list[dict] = []

    for year_dir in sorted(content.iterdir()):
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        year = int(year_dir.name)
        if year < args.from_year or year > args.to_year:
            continue
        for tex in sorted(year_dir.glob("*.tex")):
            for rec in parse_paper(tex, year, stats):
                path = rec.get("figure_path")
                if not path:
                    continue
                figure_file = root / path
                if not figure_file.exists():
                    print(f"[缺失] {rec['code']} -> {path}")
                    continue
                out_file = SVG_DIR / str(year) / f"{rec['code']}.svg"
                jobs.append(
                    {
                        "id": rec["code"],
                        "out": str(out_file),
                        "source": figure_file.read_text(encoding="utf-8", errors="ignore"),
                        "url": f"/static/figures/{year}/{rec['code']}.svg",
                        "path": path,
                    }
                )
                if args.limit and len(jobs) >= args.limit:
                    break
            if args.limit and len(jobs) >= args.limit:
                break
        if args.limit and len(jobs) >= args.limit:
            break

    if not jobs:
        print("没有可渲染的配图")
        return 0

    print(f"待渲染 {len(jobs)} 张配图")
    with tempfile.TemporaryDirectory() as tmp:
        jobs_file = Path(tmp) / "jobs.json"
        jobs_file.write_text(json.dumps(jobs, ensure_ascii=False), encoding="utf-8")
        subprocess.run(["node", str(RENDER_JS), str(jobs_file)], check=True, cwd=str(PROJECT_ROOT))
        results = json.loads(Path(str(jobs_file) + ".result.json").read_text(encoding="utf-8"))

    ok_ids = {r["id"] for r in results if r.get("ok")}
    failed = [r for r in results if not r.get("ok")]
    for item in failed[:10]:
        print(f"[失败] {item['id']}: {item.get('error', '')[:120]}")

    sys.path.insert(0, str(BACKEND_DIR))
    from sqlalchemy import select  # noqa: E402

    import app.models  # noqa: E402,F401
    import app.models.associations  # noqa: E402,F401
    from app.db.base import Base, SessionLocal, engine  # noqa: E402
    from app.models.question import Question, QuestionFigure  # noqa: E402

    Base.metadata.create_all(bind=engine)

    inserted = updated = 0
    with SessionLocal() as db:
        for job in jobs:
            if job["id"] not in ok_ids:
                continue
            question_id = db.scalar(select(Question.id).where(Question.code == job["id"]))
            if not question_id:
                continue
            existing = db.scalar(
                select(QuestionFigure).where(QuestionFigure.question_id == question_id)
            )
            if existing:
                existing.url = job["url"]
                existing.source_path = job["path"]
                updated += 1
            else:
                db.add(
                    QuestionFigure(
                        question_id=question_id, url=job["url"], source_path=job["path"]
                    )
                )
                inserted += 1
        db.commit()

    print(f"完成：成功 {len(ok_ids)}，新增记录 {inserted}，更新 {updated}，失败 {len(failed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
