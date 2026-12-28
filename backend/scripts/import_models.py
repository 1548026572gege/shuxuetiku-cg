"""母题—变式批量导入：按 JSON 清单幂等写入题库并建立关联。

清单格式见 `backend/data/models_seed.json`：每道母题带 `variants` 列表，
导入后会自动建立 `question_relation`（母题 → 变式），并按 `kp_code` 挂主考点。

用法：
    python scripts/import_models.py                       # 预览，不写库
    python scripts/import_models.py --apply               # 新建缺失条目
    python scripts/import_models.py --apply --update      # 同时覆盖已存在条目的内容
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: F401
import app.models.associations  # noqa: F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.knowledge import KnowledgePoint  # noqa: E402
from app.models.question import Question, QuestionRelation  # noqa: E402

DEFAULT_FILE = Path(__file__).resolve().parents[1] / "data" / "models_seed.json"
CONTENT_FIELDS = (
    "origin",
    "stem",
    "answer",
    "analysis",
    "board_content",
    "tips",
    "summary",
    "pitfalls",
    "question_type",
    "difficulty",
    "score",
    "stage",
    "options",
)


def validate(item: dict, label: str, errors: list[str]) -> None:
    for field in ("code", "stem", "answer", "analysis"):
        if not str(item.get(field) or "").strip():
            errors.append(f"{label} 缺少必填字段 {field}")
    if len(str(item.get("analysis") or "")) < 10:
        errors.append(f"{label} 解析过短（少于 10 字）")
    if item.get("question_type") in (1, 2) and len(item.get("options") or []) < 4:
        errors.append(f"{label} 是选择/多选题，但选项少于 4 个")


def apply_item(db, item: dict, kp: KnowledgePoint | None, update: bool) -> tuple[Question, bool, bool]:
    """返回 (题目, 是否新建, 是否写入)。已存在且未加 --update 时原样返回。"""
    existing = db.execute(select(Question).where(Question.code == item["code"])).scalars().first()
    if existing is not None and not update:
        return existing, False, False
    is_new = existing is None
    if is_new:
        existing = Question(code=item["code"])
        db.add(existing)
    existing.primary_kp_id = kp.id if kp is not None else None
    existing.status = 2
    for field in CONTENT_FIELDS:
        if field in item:
            setattr(existing, field, item[field])
    # 主考点之外同步多对多关联，保证按考点检索与考点题量统计一致
    if kp is not None and kp not in existing.knowledge_points:
        existing.knowledge_points.append(kp)
    db.flush()
    return existing, is_new, True


def main() -> int:
    parser = argparse.ArgumentParser(description="导入母题—变式清单")
    parser.add_argument("--file", type=Path, default=DEFAULT_FILE, help="清单路径")
    parser.add_argument("--apply", action="store_true", help="实际写入（默认只预览）")
    parser.add_argument("--update", action="store_true", help="覆盖已存在条目的内容")
    args = parser.parse_args()

    data = json.loads(args.file.read_text(encoding="utf-8"))
    models = data.get("models") or []
    if not models:
        raise SystemExit("清单里没有 models 条目")

    errors: list[str] = []
    for index, model in enumerate(models, start=1):
        # 来源类型按角色补默认值，避免清单漏写时被当成真题入库
        model.setdefault("origin", "母题")
        for variant in model.get("variants") or []:
            variant.setdefault("origin", "变式")
        validate(model, f"第 {index} 个母题（{model.get('code')}）", errors)
        for variant in model.get("variants") or []:
            validate(variant, f"变式 {variant.get('code')}", errors)
    if errors:
        print("清单校验失败：")
        for error in errors:
            print(f"  - {error}")
        return 1

    with SessionLocal() as db:
        created = updated = skipped = relations = 0
        for model in models:
            kp = None
            if model.get("kp_code"):
                kp = db.execute(
                    select(KnowledgePoint).where(KnowledgePoint.code == model["kp_code"])
                ).scalars().first()
                if kp is None:
                    print(f"  警告：考点 {model['kp_code']} 不存在，{model['code']} 将不挂考点")

            print(f"母题 {model['code']}：{model['stem'][:36]}…")
            if not args.apply:
                print(f"  变式 {len(model.get('variants') or [])} 道")
                continue

            parent, parent_new, parent_changed = apply_item(db, model, kp, args.update)
            created += int(parent_new)
            updated += int(parent_changed and not parent_new)
            skipped += int(not parent_changed)

            for order, variant in enumerate(model.get("variants") or [], start=1):
                child, child_new, child_changed = apply_item(db, variant, kp, args.update)
                created += int(child_new)
                updated += int(child_changed and not child_new)
                skipped += int(not child_changed)
                relation = db.execute(
                    select(QuestionRelation).where(
                        QuestionRelation.from_question_id == parent.id,
                        QuestionRelation.to_question_id == child.id,
                    )
                ).scalars().first()
                if relation is None:
                    db.add(
                        QuestionRelation(
                            from_question_id=parent.id,
                            to_question_id=child.id,
                            relation_type="变式",
                            change_point=variant.get("change_point"),
                            sort_order=order,
                        )
                    )
                    relations += 1
                print(f"  变式 {variant['code']} 已挂接")

        if not args.apply:
            print("\n预览模式：未修改数据。确认后加 --apply 写入。")
            return 0

        db.commit()

        total_models = db.execute(
            select(Question).where(Question.origin == "母题")
        ).scalars().all()
        total_variants = db.execute(
            select(Question).where(Question.origin == "变式")
        ).scalars().all()
        print(
            f"\n完成：新建 {created} 道、覆盖 {updated} 道、跳过 {skipped} 道、新增关联 {relations} 条；"
            f"当前题库共母题 {len(total_models)} 道、变式 {len(total_variants)} 道"
        )
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
