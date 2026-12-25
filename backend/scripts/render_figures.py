"""把试题中的 TikZ 配图预渲染为 SVG 并登记到 question_figure 表（支持一题多图）。

依赖：tools/tikz 下安装 node-tikzjax（无需安装 TeX Live）
    npm install --prefix tools/tikz

用法：
    python scripts/render_figures.py --repo <Compilation 仓库路径> --from-year 1977 --to-year 2026
    python scripts/render_figures.py --repo <仓库路径> --from-year 2024 --to-year 2024 --reset-figures
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from import_gaokao_compilation import parse_paper  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_ROOT = BACKEND_DIR.parent
SVG_DIR = BACKEND_DIR / "app" / "static" / "figures"
RENDER_JS = Path(__file__).resolve().parent / "render_tikz.js"


def main() -> int:
    parser = argparse.ArgumentParser(description="预渲染题目 TikZ 配图（支持一题多图）")
    parser.add_argument("--repo", required=True, help="Gaokao-Math-Problems-Compilation 本地路径")
    parser.add_argument("--from-year", type=int, default=2024)
    parser.add_argument("--to-year", type=int, default=2024)
    parser.add_argument("--limit", type=int, default=0, help="限制渲染题目数（调试用）")
    parser.add_argument("--reset-figures", action="store_true", help="清空配图表后重建")
    parser.add_argument("--only-missing", action="store_true", help="只渲染尚无 SVG 的图")
    args = parser.parse_args()

    root = Path(args.repo)
    content = root / "content"
    if not content.exists():
        print(f"未找到目录：{content}")
        return 1

    stats = {"figures": 0, "no_answer": 0}
    jobs: list[dict] = []
    question_count = 0

    for year_dir in sorted(content.iterdir()):
        if not year_dir.is_dir() or not year_dir.name.isdigit():
            continue
        year = int(year_dir.name)
        if year < args.from_year or year > args.to_year:
            continue
        for tex in sorted(year_dir.glob("*.tex")):
            for rec in parse_paper(tex, year, stats):
                paths = rec.get("figure_paths") or []
                if not paths:
                    continue
                question_count += 1
                for idx, path in enumerate(paths, start=1):
                    figure_file = root / path
                    if not figure_file.exists():
                        print(f"[缺失] {rec['code']} -> {path}")
                        continue
                    name = f"{rec['code']}.svg" if len(paths) == 1 else f"{rec['code']}-{idx}.svg"
                    out_file = SVG_DIR / str(year) / name
                    if args.only_missing and out_file.exists():
                        continue
                    jobs.append(
                        {
                            "id": f"{rec['code']}#{idx}",
                            "question": rec["code"],
                            "order": idx,
                            "out": str(out_file),
                            "url": f"/static/figures/{year}/{name}",
                            "path": path,
                            "source": figure_file.read_text(encoding="utf-8", errors="ignore"),
                        }
                    )
                if args.limit and question_count >= args.limit:
                    break
            if args.limit and question_count >= args.limit:
                break
        if args.limit and question_count >= args.limit:
            break

    if not jobs:
        print("没有可渲染的配图")
        return 0

    print(f"待渲染 {len(jobs)} 张配图，涉及 {question_count} 道题")
    results: list[dict] = []
    with tempfile.TemporaryDirectory() as tmp:

        def run_chunk(index: int, chunk: list[dict]) -> list[dict]:
            """跑一个分片；渲染器在个别输入上会硬崩溃，按 journal 续跑到跑完为止。"""
            jobs_file = Path(tmp) / f"jobs_{index}.json"
            journal = Path(str(jobs_file) + ".result.jsonl")
            chunk_results: list[dict] = []
            remaining = chunk
            while remaining:
                jobs_file.write_text(
                    json.dumps(remaining, ensure_ascii=False), encoding="utf-8"
                )
                proc = subprocess.Popen(
                    ["node", str(RENDER_JS), str(jobs_file)],
                    cwd=str(PROJECT_ROOT),
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                output, _ = proc.communicate()
                print((output or "").strip()[-160:])
                done: dict[str, dict] = {}
                if journal.exists():
                    for line in journal.read_text(encoding="utf-8").splitlines():
                        if not line.strip():
                            continue
                        rec = json.loads(line)
                        if "ok" in rec:
                            done[rec["id"]] = rec
                # 一条 start 之后没有结果，说明渲染器在该条上异常退出
                crashed = False
                next_remaining: list[dict] = []
                for job in remaining:
                    rec = done.get(job["id"])
                    if rec is not None:
                        chunk_results.append(rec)
                    elif not crashed:
                        crashed = True
                        chunk_results.append(
                            {"id": job["id"], "ok": False, "error": "渲染器异常退出"}
                        )
                    else:
                        next_remaining.append(job)
                if not crashed:
                    break
                remaining = next_remaining
            return chunk_results

        worker_count = max(
            1, min(6, (len(jobs) + 199) // 200, max(1, (os.cpu_count() or 2) - 1))
        )
        chunks = [jobs[i::worker_count] for i in range(worker_count)]
        with ThreadPoolExecutor(max_workers=worker_count) as pool:
            futures = [
                pool.submit(run_chunk, index, chunk)
                for index, chunk in enumerate(chunks)
                if chunk
            ]
            for future in futures:
                results.extend(future.result())

    ok_ids = {r["id"] for r in results if r.get("ok")}
    failed = [r for r in results if not r.get("ok")]
    for item in failed[:10]:
        print(f"[失败] {item['id']}: {item.get('error', '')[:120]}")

    sys.path.insert(0, str(BACKEND_DIR))
    from sqlalchemy import delete, select  # noqa: E402

    import app.models  # noqa: E402,F401
    import app.models.associations  # noqa: E402,F401
    from app.db.base import Base, SessionLocal, engine  # noqa: E402
    from app.models.question import Question, QuestionFigure  # noqa: E402

    if args.reset_figures:
        QuestionFigure.__table__.drop(bind=engine, checkfirst=True)
    Base.metadata.create_all(bind=engine)

    # 按题目分组，整题替换，保证同一题的图有序且不残留旧记录
    by_question: dict[str, list[dict]] = {}
    for job in jobs:
        if job["id"] in ok_ids:
            by_question.setdefault(job["question"], []).append(job)

    inserted = 0
    with SessionLocal() as db:
        codes = list(by_question.keys())
        for start in range(0, len(codes), 500):
            chunk = codes[start : start + 500]
            rows = db.execute(
                select(Question.id, Question.code).where(Question.code.in_(chunk))
            ).all()
            id_by_code = {code: qid for qid, code in rows}
            for code in chunk:
                question_id = id_by_code.get(code)
                if not question_id:
                    continue
                if not args.only_missing:
                    db.execute(
                        delete(QuestionFigure).where(QuestionFigure.question_id == question_id)
                    )
                for job in sorted(by_question[code], key=lambda j: j["order"]):
                    existing = db.scalar(
                        select(QuestionFigure).where(
                            QuestionFigure.question_id == question_id,
                            QuestionFigure.sort_order == job["order"],
                        )
                    )
                    if existing:
                        existing.url = job["url"]
                        existing.source_path = job["path"]
                    else:
                        db.add(
                            QuestionFigure(
                                question_id=question_id,
                                sort_order=job["order"],
                                url=job["url"],
                                source_path=job["path"],
                            )
                        )
                    inserted += 1
            db.commit()

    print(f"完成：题目 {len(by_question)} 道，图片记录 {inserted} 条，失败 {len(failed)} 张")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
