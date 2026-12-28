"""AI 批改评测：固定题集 + 重复采样，量化分数稳定性。

做三件事：
1. 从题库取固定的一组解答题（默认 20 道，按 id 排序，结果可复现）；
2. 每道题构造两份作答——标准答案（应得高分）与「解：略」（应得低分）；
3. 每份作答重复调用 N 次（默认 3 次），统计同一答案的分数极差与标准差。

用法：
    python scripts/ai_eval.py --user tester                # 真实调用，会产生模型费用
    python scripts/ai_eval.py --user tester --limit 5 --repeats 2
    python scripts/ai_eval.py --user tester --dry-run      # 只列出题集，不调用模型

报告写到 scripts/reports/ai_eval_<时间戳>.json（不入 Git）。
"""

from __future__ import annotations

import argparse
import json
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
            cases.append(
                {
                    "question_id": question.id,
                    "code": question.code,
                    "year": question.year,
                    "paper": question.paper,
                    "full_score": full_score,
                    "only_answer": good,
                    "empty_answer": bad,
                }
            )

        good_ranges = [case["only_answer"]["range"] for case in cases if case["only_answer"]["range"] is not None]
        empty_ranges = [case["empty_answer"]["range"] for case in cases if case["empty_answer"]["range"] is not None]
        good_means = [case["only_answer"]["mean"] for case in cases if case["only_answer"]["mean"] is not None]
        empty_means = [case["empty_answer"]["mean"] for case in cases if case["empty_answer"]["mean"] is not None]
        failed = sum(
            case["only_answer"]["failed"] + case["empty_answer"]["failed"] for case in cases
        )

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
            "failed_calls": failed,
        }

        print("\n汇总")
        print(f"  标准答案平均得分：{summary['answer_full_marks_mean']}")
        print(f"  空泛作答平均得分：{summary['empty_answer_mean']}")
        print(f"  同答案分数极差均值：满分作答 {summary['answer_full_marks_range_avg']} 分，"
              f"空泛作答 {summary['empty_answer_range_avg']} 分（>2 分即不稳定）")
        print(f"  调用失败：{failed} 次")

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
