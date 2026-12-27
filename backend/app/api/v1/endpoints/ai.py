"""AI 批改接口：模型商信息、用户自带 Key 的设置、连通测试、解答题批改与分步解析/变式题生成。"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.db.base import get_db
from app.models.ai import UserAiSetting
from app.models.billing import WalletLedger
from app.models.content import ContentAudit
from app.models.question import Question
from app.schemas.ai import (
    AiGradeIn,
    AiGradeOut,
    AiProviderOut,
    AiSettingIn,
    AiSettingOut,
    AiSolveOut,
    AiVariantIn,
    AiVariantItem,
    AiVariantOut,
)
from app.services.ai import (
    PROVIDERS,
    PROVIDER_KEYS,
    decrypt_key,
    encrypt_key,
    friendly_error,
    generate_variant,
    grade_answer,
    mask_key,
    solve_question,
    test_setting,
)
from app.services.billing import BillingError, charge, refund

router = APIRouter()


def _charge_ai(
    db: Session, user_id: int, item_code: str, question_id: int
) -> WalletLedger:
    """真正调用模型前按次扣费；余额不足 / 版本未开通时抛对应状态码。"""
    try:
        return charge(
            db,
            user_id,
            item_code,
            1,
            related_type="question",
            related_id=question_id,
        )
    except BillingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


def _get_setting(db: Session, user_id: int) -> UserAiSetting | None:
    return db.execute(
        select(UserAiSetting).where(UserAiSetting.user_id == user_id)
    ).scalars().first()


def _setting_out(setting: UserAiSetting) -> AiSettingOut:
    return AiSettingOut(
        provider=setting.provider,
        model=setting.model,
        base_url=setting.base_url,
        api_key=mask_key(decrypt_key(setting.api_key)),
        enabled=setting.enabled,
        updated_at=setting.updated_at,
    )


@router.get("/ai/providers", response_model=list[AiProviderOut], summary="可选模型商与接入指引")
def list_providers() -> list[AiProviderOut]:
    return [AiProviderOut(**item) for item in PROVIDERS]


@router.get("/ai/settings", response_model=AiSettingOut, summary="读取当前用户的 AI 配置")
def read_setting(
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AiSettingOut:
    setting = _get_setting(db, user_id)
    if setting is None:
        return AiSettingOut(
            provider="deepseek", model="", base_url="", api_key="", enabled=True
        )
    return _setting_out(setting)


@router.put("/ai/settings", response_model=AiSettingOut, summary="保存 AI 配置")
def save_setting(
    payload: AiSettingIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AiSettingOut:
    if payload.provider not in PROVIDER_KEYS:
        raise HTTPException(status_code=400, detail="不支持的模型商")
    setting = _get_setting(db, user_id)
    if setting is None:
        setting = UserAiSetting(user_id=user_id)
        db.add(setting)
    setting.provider = payload.provider
    setting.model = payload.model.strip()
    setting.base_url = payload.base_url.strip()
    setting.enabled = payload.enabled
    # 空 Key 表示沿用已保存的值
    if payload.api_key.strip():
        setting.api_key = encrypt_key(payload.api_key.strip())
    db.commit()
    db.refresh(setting)
    return _setting_out(setting)


@router.post("/ai/settings/test", summary="测试已保存的配置是否可用")
def test_connection(
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    setting = _get_setting(db, user_id)
    if setting is None or not setting.api_key:
        return {"ok": False, "message": "请先保存模型配置后再测试连接"}
    if not setting.base_url or not setting.model:
        return {"ok": False, "message": "请先填写 base_url 与模型名"}
    ok, message = test_setting(setting)
    return {"ok": ok, "message": message}


@router.post("/ai/grade", response_model=AiGradeOut, summary="AI 批改解答题")
def grade(
    payload: AiGradeIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AiGradeOut:
    question = db.get(Question, payload.question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    setting = _get_setting(db, user_id)
    if setting is None or not setting.api_key:
        raise HTTPException(status_code=400, detail="请先在 AI 设置页配置模型")
    # 校验都通过、确定要真的调模型时才扣费
    ledger = _charge_ai(db, user_id, "ai_grade", question.id)
    try:
        result = grade_answer(question, payload.answer, payload.max_score, setting)
    except RuntimeError as exc:
        refund(db, ledger, "AI 批改失败自动退回")
        raise HTTPException(status_code=502, detail=friendly_error(str(exc))) from exc

    # 模型没给出可解析的结果（分数、得分点、错因、建议全空）时不收费
    if result["score"] is None and not (result["points"] or result["mistakes"] or result["suggestion"]):
        refund(db, ledger, "AI 批改未返回有效结果自动退回")
        raise HTTPException(status_code=502, detail="模型未返回有效批改结果，已退回本次扣费，请重试")

    # 批改结果进入审核队列，等待教师复核
    db.add(
        ContentAudit(
            question_id=question.id,
            source="ai",
            model=setting.model,
            output=result["analysis"] or "（模型未返回分析文本）",
            status="pending",
        )
    )
    db.commit()
    return AiGradeOut(**result)


def _require_question(db: Session, question_id: int) -> Question:
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    return question


def _require_setting(db: Session, user_id: int) -> UserAiSetting:
    setting = _get_setting(db, user_id)
    if setting is None or not setting.api_key:
        raise HTTPException(status_code=400, detail="请先在 AI 设置页配置模型")
    return setting


@router.post("/ai/solve/{question_id}", response_model=AiSolveOut, summary="AI 分步解析")
def solve(
    question_id: int,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AiSolveOut:
    question = _require_question(db, question_id)
    setting = _require_setting(db, user_id)
    ledger = _charge_ai(db, user_id, "ai_analysis", question.id)
    try:
        analysis = solve_question(question, setting)
    except RuntimeError as exc:
        refund(db, ledger, "AI 解析失败自动退回")
        raise HTTPException(status_code=502, detail=friendly_error(str(exc))) from exc

    # 空文本同样不该收费
    if not (analysis or "").strip():
        refund(db, ledger, "AI 解析未返回内容自动退回")
        raise HTTPException(status_code=502, detail="模型未返回解析内容，已退回本次扣费，请重试")

    # 解析先进审核队列，教师通过后再写入题目
    audit = ContentAudit(
        question_id=question.id,
        source="ai",
        model=setting.model,
        output=analysis or "（模型未返回解析文本）",
        status="pending",
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)
    return AiSolveOut(analysis=analysis, audit_id=audit.id)


@router.post("/ai/variant/{question_id}", response_model=AiVariantOut, summary="AI 生成变式题")
def variant(
    payload: AiVariantIn,
    question_id: int,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AiVariantOut:
    question = _require_question(db, question_id)
    setting = _require_setting(db, user_id)
    ledger = _charge_ai(db, user_id, "ai_variant", question.id)
    try:
        items = generate_variant(question, payload.count, setting)
    except RuntimeError as exc:
        refund(db, ledger, "AI 变式生成失败自动退回")
        raise HTTPException(status_code=502, detail=friendly_error(str(exc))) from exc

    # 一道变式都没生成出来时退回
    if not items:
        refund(db, ledger, "AI 变式未返回内容自动退回")
        raise HTTPException(status_code=502, detail="模型未返回变式题，已退回本次扣费，请重试")

    # 每道变式单独入队，首行标注序号便于教师区分
    audit_ids: list[int] = []
    for index, item in enumerate(items, start=1):
        audit = ContentAudit(
            question_id=question.id,
            source="ai",
            model=setting.model,
            output=f"变式 {index}\n{json.dumps(item, ensure_ascii=False)}",
            status="pending",
        )
        db.add(audit)
        db.flush()
        audit_ids.append(audit.id)
    db.commit()
    return AiVariantOut(
        items=[AiVariantItem(**item) for item in items],
        audit_ids=audit_ids,
    )
