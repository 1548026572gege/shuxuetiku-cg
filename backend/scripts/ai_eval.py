"""AI 批改评测：固定题集 + 重复采样，量化分数稳定性。

做三件事：
1. 从题库取固定的一组解答题（默认 20 道，按 id 排序，结果可复现）；
2. 每道题构造两份作答——标准答案（应得高分）与「解：略」（应得低分）；
   加 --partial 时再补一份「部分作答」（标准答案前半段，应得中间分），
   加 --solution 时再补一份「完整解析」（参考解析全文，应接近满分）；
3. 每份作答重复调用 N 次（默认 3 次），统计同一答案的分数极差与标准差。

用法：
    python scripts/ai_eval.py --user tester                # 真实调用，会产生模型费用
    python scripts/ai_eval.py --user tester --limit 5 --repeats 2
    python scripts/ai_eval.py --user tester --limit 5 --repeats 1 --partial
    python scripts/ai_eval.py --user tester --dry-run      # 只列出题集，不调用模型

报告写到 scripts/reports/ai_eval_<时间戳>.json（不入 Git）。
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: F401  注册全部模型，避免关系解析失败
import app.models.associations  # noqa: F401  注册 question_kp / question_tag 关联表
from app.db.base import SessionLocal  # noqa: E402
from app.models.ai import UserAiSetting  # noqa: E402
from app.models.learning import User  # noqa: E402
from app.models.question import Question  # noqa: E402
from app.services import ai  # noqa: E402

LOW_ANSWER = "解：略。"
REPORT_DIR = Path(__file__).resolve().parent / "reports"


def build_partial_answer(answer: str) -> str:
    """取标准答案的前半段当「做了一半」的作答，用来检验 AI 是否按步给分。"""
    text = (answer or "").strip()
    if len(text) < 20:
        return text
    # 优先按句子切分再取前半，避免把公式截成半截导致误判
    segments = [seg for seg in re.split(r"(?<=[。；])", text) if seg.strip()]
    if len(segments) >= 2:
        return "".join(segments[: max(1, len(segments) // 2)])
    return text[: len(text) // 2]


def load_cases(db, limit: int) -> list[Question]:
    """固定题集：解答/证明题、有分值、有参考答案与解析，按 id 升序。"""
    stmt = (
        select(Question)
        .where(
            Question.question_type.in_((4, 5)),
            Question.score.is_not(None),
            Question.answer.is_not(None),
            Question.analysis.is_not(None),
            Question.status == 2,
        )
        .order_by(Question.id)
        .limit(limit)
    )
    return list(db.execute(stmt).scalars().all())


def load_setting(db, username: str) -> tuple[UserAiSetting, str]:
    user = db.execute(select(User).where(User.username == username)).scalars().first()
    if user is None:
        raise SystemExit(f"用户 {username} 不存在")
    setting = db.execute(
        select(UserAiSetting).where(UserAiSetting.user_id == user.id)
    ).scalars().first()
    if setting is None or not setting.api_key:
        raise SystemExit(f"用户 {username} 尚未在「AI 设置」里配置模型与 API Key")
    return setting, user.username


def sample(setting: UserAiSetting, question: Question, answer: str, repeats: int) -> dict:
    scores: list[float | None] = []
    for _ in range(repeats):
        try:
            result = ai.grade_answer(question, answer, float(question.score or 12), setting)
            scores.append(result.get("score"))
        except Exception as err:  # noqa: BLE001 网络或模型错误都记进报告
            scores.append(None)
            print(f"    调用失败：{ai.friendly_error(str(err))}")
    valid = [value for value in scores if value is not None]
    return {
        "scores": scores,
        "mean": round(statistics.fmean(valid), 2) if valid else None,
        "stdev": round(statistics.pstdev(valid), 2) if len(valid) > 1 else 0.0,
        "range": round(max(valid) - min(valid), 2) if valid else None,
        "failed": len(scores) - len(valid),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="AI 批改评测与分数稳定性检查")
    parser.add_argument("--user", required=True, help="使用哪个账号的 AI 配置（需已配置 Key）")
    parser.add_argument("--limit", type=int, default=20, help="题集大小，默认 20")
    parser.add_argument("--repeats", type=int, default=3, help="每题每份作答重复次数，默认 3")
    parser.add_argument(
        "--partial",
        action="store_true",
        help="额外采样一份「部分作答」（标准答案前半段），用于检验按步给分",
    )
    parser.add_argument(
        "--solution",
        action="store_true",
        help="额外采样一份「完整解析」（参考解析全文，应接近满分），用于检验按步给分不漏分",
    )
    parser.add_argument("--dry-run", action="store_true", help="只打印题集，不调用模型")
    args = parser.parse_args()

    with SessionLocal() as db:
        questions = load_cases(db, args.limit)
        if not questions:
            raise SystemExit("题库里没有符合条件的解答题（需有分值、答案与解析）")

        print(f"固定题集 {len(questions)} 道（按 id 升序）：")
        for question in questions:
            print(
                f"  {question.id:>6} {question.code:<26} {question.year or '-'} "
                f"{question.paper or '-'} 满分 {question.score:g}"
            )

        if args.dry_run:
            print("\n预览模式：未调用模型。去掉 --dry-run 即开始真实评测。")
            return 0

        setting, username = load_setting(db, args.user)
        print(f"\n使用账号 {username} 的配置：{setting.provider} / {setting.model}，"
              f"每题每份作答重复 {args.repeats} 次\n")

        cases = []
        for index, question in enumerate(questions, start=1):
            full_score = float(question.score or 12)
            print(f"[{index}/{len(questions)}] {question.code}（满分 {full_score:g}）")
            good = sample(setting, question, question.answer or "", args.repeats)
            bad = sample(setting, question, LOW_ANSWER, args.repeats)
            print(f"    标准答案 {good['scores']} ｜ 空泛作答 {bad['scores']}")
            case = {
                "question_id": question.id,
                "code": question.code,
                "year": question.year,
                "paper": question.paper,
                "full_score": full_score,
                "only_answer": good,
                "empty_answer": bad,
            }
            if args.partial:
                half = sample(setting, question, build_partial_answer(question.answer or ""), args.repeats)
                print(f"    部分作答 {half['scores']}")
                case["partial_answer"] = half
            if args.solution:
                solution = sample(setting, question, question.analysis or "", args.repeats)
                print(f"    完整解析 {solution['scores']}")
                case["solution_answer"] = solution
            cases.append(case)

        good_ranges = [case["only_answer"]["range"] for case in cases if case["only_answer"]["range"] is not None]
        empty_ranges = [case["empty_answer"]["range"] for case in cases if case["empty_answer"]["range"] is not None]
        good_means = [case["only_answer"]["mean"] for case in cases if case["only_answer"]["mean"] is not None]
        empty_means = [case["empty_answer"]["mean"] for case in cases if case["empty_answer"]["mean"] is not None]

        summary = {
            "cases": len(cases),
            "repeats": args.repeats,
            "provider": setting.provider,
            "model": setting.model,
            "answer_full_marks_mean": round(statistics.fmean(good_means), 2) if good_means else None,
            "empty_answer_mean": round(statistics.fmean(empty_means), 2) if empty_means else None,
            # 极差越小越稳定；> 2 分说明同一答案的评分不可复现，需要教师复核
            "answer_full_marks_range_avg": round(statistics.fmean(good_ranges), 2) if good_ranges else None,
            "empty_answer_range_avg": round(statistics.fmean(empty_ranges), 2) if empty_ranges else None,
        }

        if args.partial:
            partial_cases = [case for case in cases if "partial_answer" in case]
            partial_means = [
                case["partial_answer"]["mean"]
                for case in partial_cases
                if case["partial_answer"]["mean"] is not None
            ]
            partial_ranges = [
                case["partial_answer"]["range"]
                for case in partial_cases
                if case["partial_answer"]["range"] is not None
            ]
            summary["partial_answer_mean"] = (
                round(statistics.fmean(partial_means), 2) if partial_means else None
            )
            summary["partial_answer_range_avg"] = (
                round(statistics.fmean(partial_ranges), 2) if partial_ranges else None
            )
            # 部分作答应落在 0 与满分之间；全 0 或全满分说明没有按步给分
            between = zero = full = 0
            for case in partial_cases:
                mean = case["partial_answer"]["mean"]
                if mean is None:
                    continue
                if mean <= 0:
                    zero += 1
                elif mean >= case["full_score"]:
                    full += 1
                else:
                    between += 1
            summary["partial_strictly_between"] = between
            summary["partial_zero"] = zero
            summary["partial_full"] = full
            summary["partial_undetermined"] = len(partial_cases) - len(partial_means)

        if args.solution:
            solution_cases = [case for case in cases if "solution_answer" in case]
            solution_means = [
                case["solution_answer"]["mean"]
                for case in solution_cases
                if case["solution_answer"]["mean"] is not None
            ]
            summary["solution_answer_mean"] = (
                round(statistics.fmean(solution_means), 2) if solution_means else None
            )
            # 完整解析应接近满分；低于 80% 说明按步给分过严或漏判步骤
            summary["solution_near_full"] = sum(
                1
                for case in solution_cases
                if case["solution_answer"]["mean"] is not None
                and case["solution_answer"]["mean"] >= case["full_score"] * 0.8
            )
            summary["solution_undetermined"] = len(solution_cases) - len(solution_means)

        summary["failed_calls"] = sum(
            case[arm]["failed"]
            for case in cases
            for arm in ("only_answer", "empty_answer", "partial_answer", "solution_answer")
            if arm in case
        )

        print("\n汇总")
        print(f"  标准答案平均得分：{summary['answer_full_marks_mean']}")
        print(f"  空泛作答平均得分：{summary['empty_answer_mean']}")
        print(f"  同答案分数极差均值：满分作答 {summary['answer_full_marks_range_avg']} 分，"
              f"空泛作答 {summary['empty_answer_range_avg']} 分（>2 分即不稳定）")
        if args.partial:
            print(f"  部分作答平均得分：{summary['partial_answer_mean']}"
                  f"（极差均值 {summary['partial_answer_range_avg']} 分）")
            print(f"  部分作答分布：中间分 {summary['partial_strictly_between']} 例，"
                  f"0 分 {summary['partial_zero']} 例，满分 {summary['partial_full']} 例，"
                  f"未判定 {summary['partial_undetermined']} 例")
        if args.solution:
            print(f"  完整解析平均得分：{summary['solution_answer_mean']}"
                  f"（≥80% 满分 {summary['solution_near_full']} 例，"
                  f"未判定 {summary['solution_undetermined']} 例）")
        print(f"  调用失败：{summary['failed_calls']} 次")

        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        report_path = REPORT_DIR / f"ai_eval_{datetime.now():%Y%m%d_%H%M%S}.json"
        report_path.write_text(
            json.dumps({"summary": summary, "cases": cases}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"\n报告已写入 {report_path}")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
