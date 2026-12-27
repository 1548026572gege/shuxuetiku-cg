from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import HTMLResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.core.config import settings
from app.db.base import get_db
from app.models.paper import Paper, PaperItem
from app.schemas.common import Message
from app.schemas.paper import (
    AnswerSheetSpec,
    AssembleDraft,
    AssembleRequest,
    PaperBlueprint,
    PaperCreate,
    PaperDetail,
    PaperItemUpdate,
    PaperSummary,
    PaperUpdate,
)
from app.services.answer_sheet import build_answer_sheet
from app.services.blueprint import build_blueprint
from app.services.billing import BillingError, charge, refund
from app.services.paper import assemble_draft, create_paper, load_paper, recalc_paper
from app.services.paper_export import VERSION_LABELS, build_paper_html
from app.services.paper_latex import build_latex, compile_latex, tectonic_path
from app.services.pdf import html_to_pdf

router = APIRouter()


def _ensure_paper(db: Session, paper_id: int) -> Paper:
    paper = load_paper(db, paper_id)
    if paper is None:
        raise HTTPException(status_code=404, detail="试卷不存在")
    return paper


@router.post("/assemble/preview", response_model=AssembleDraft, summary="组卷预览（按规则抽题）")
def preview_assemble(payload: AssembleRequest, db: Session = Depends(get_db)) -> AssembleDraft:
    if not payload.sections:
        raise HTTPException(status_code=400, detail="请至少选择一个题型分段")
    return assemble_draft(db, payload)


@router.get("/custom", response_model=list[PaperSummary], summary="我的试卷列表")
def list_papers(db: Session = Depends(get_db)) -> list[PaperSummary]:
    papers = db.execute(select(Paper).order_by(Paper.id.desc())).scalars().all()
    return [PaperSummary.model_validate(paper) for paper in papers]


@router.post("/custom", response_model=PaperDetail, summary="保存组卷结果")
def save_paper(
    payload: PaperCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> PaperDetail:
    paper = create_paper(db, payload, user_id)
    if not paper.items:
        raise HTTPException(status_code=400, detail="题目不存在，无法保存试卷")
    loaded = load_paper(db, paper.id)
    return PaperDetail.model_validate(loaded)


@router.get("/custom/{paper_id}", response_model=PaperDetail, summary="试卷详情")
def get_paper(paper_id: int, db: Session = Depends(get_db)) -> PaperDetail:
    return PaperDetail.model_validate(_ensure_paper(db, paper_id))


@router.get("/custom/{paper_id}/blueprint", response_model=PaperBlueprint, summary="双向细目表与覆盖检查")
def get_blueprint(paper_id: int, db: Session = Depends(get_db)) -> PaperBlueprint:
    return build_blueprint(db, _ensure_paper(db, paper_id))


@router.get(
    "/custom/{paper_id}/answer-sheet",
    response_model=AnswerSheetSpec,
    summary="按试卷生成答题卡版式参数",
)
def get_answer_sheet(paper_id: int, db: Session = Depends(get_db)) -> AnswerSheetSpec:
    return build_answer_sheet(_ensure_paper(db, paper_id))


@router.patch("/custom/{paper_id}", response_model=PaperDetail, summary="更新试卷信息")
def update_paper(paper_id: int, payload: PaperUpdate, db: Session = Depends(get_db)) -> PaperDetail:
    paper = _ensure_paper(db, paper_id)
    data = payload.model_dump(exclude_none=True)
    for key, value in data.items():
        setattr(paper, key, value)
    db.commit()
    return PaperDetail.model_validate(_ensure_paper(db, paper_id))


@router.delete("/custom/{paper_id}", response_model=Message, summary="删除试卷")
def delete_paper(paper_id: int, db: Session = Depends(get_db)) -> Message:
    paper = _ensure_paper(db, paper_id)
    db.delete(paper)
    db.commit()
    return Message(detail="试卷已删除")


@router.patch("/custom/{paper_id}/items/{item_id}", response_model=PaperDetail, summary="调整题目分值")
def update_item(
    paper_id: int,
    item_id: int,
    payload: PaperItemUpdate,
    db: Session = Depends(get_db),
) -> PaperDetail:
    paper = _ensure_paper(db, paper_id)
    item = db.get(PaperItem, item_id)
    if item is None or item.paper_id != paper_id:
        raise HTTPException(status_code=404, detail="试卷题目不存在")
    item.score = payload.score
    recalc_paper(paper)
    db.commit()
    return PaperDetail.model_validate(_ensure_paper(db, paper_id))


@router.delete("/custom/{paper_id}/items/{item_id}", response_model=PaperDetail, summary="从试卷移除题目")
def delete_item(paper_id: int, item_id: int, db: Session = Depends(get_db)) -> PaperDetail:
    paper = _ensure_paper(db, paper_id)
    item = db.get(PaperItem, item_id)
    if item is None or item.paper_id != paper_id:
        raise HTTPException(status_code=404, detail="试卷题目不存在")
    db.delete(item)
    db.flush()
    for order, remaining in enumerate(paper.items, start=1):
        remaining.order_no = order
    recalc_paper(paper)
    db.commit()
    return PaperDetail.model_validate(_ensure_paper(db, paper_id))


def _katex_base() -> str:
    return f"{settings.API_BASE_URL.rstrip('/')}/static/katex"


@router.get("/custom/{paper_id}/export.html", response_class=HTMLResponse, summary="导出可打印 HTML")
def export_paper_html(
    paper_id: int,
    version: str = Query("question", pattern="^(question|answer|analysis)$"),
    db: Session = Depends(get_db),
) -> HTMLResponse:
    paper = _ensure_paper(db, paper_id)
    return HTMLResponse(build_paper_html(paper, version, _katex_base()))


@router.get("/custom/{paper_id}/export.pdf", summary="导出 PDF")
def export_paper_pdf(
    paper_id: int,
    version: str = Query("question", pattern="^(question|answer|analysis)$"),
    db: Session = Depends(get_db),
) -> Response:
    paper = _ensure_paper(db, paper_id)
    url = f"{settings.API_BASE_URL.rstrip('/')}/api/papers/custom/{paper_id}/export.html?version={version}"
    try:
        content = html_to_pdf(url)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    filename = f"{paper.title}-{VERSION_LABELS.get(version, '题目版')}.pdf"
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
    return Response(content=content, media_type="application/pdf", headers=headers)


@router.get("/custom/{paper_id}/export.tex", summary="导出 LaTeX 源码")
def export_paper_tex(
    paper_id: int,
    version: str = Query("question", pattern="^(question|answer|analysis)$"),
    db: Session = Depends(get_db),
) -> Response:
    paper = _ensure_paper(db, paper_id)
    tex, _ = build_latex(db, paper, version)
    filename = f"{paper.title}-{VERSION_LABELS.get(version, '题目版')}.tex"
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
    return Response(content=tex.encode("utf-8"), media_type="application/x-tex", headers=headers)


@router.get("/custom/{paper_id}/export-latex.pdf", summary="Tectonic 编译 LaTeX 版 PDF")
def export_paper_latex_pdf(
    paper_id: int,
    version: str = Query("question", pattern="^(question|answer|analysis)$"),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Response:
    paper = _ensure_paper(db, paper_id)
    if tectonic_path() is None:
        raise HTTPException(
            status_code=503,
            detail="未找到 Tectonic，请先安装并配置 APP_TECTONIC_PATH（见部署文档 8.8）",
        )
    # 编译前按份扣费（试卷不存在、Tectonic 缺失时已先返回）
    try:
        ledger = charge(
            db, user_id, "export_pdf", 1, related_type="paper", related_id=paper.id
        )
    except BillingError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc
    tex, assets = build_latex(db, paper, version)
    try:
        content = compile_latex(tex, assets)
    except RuntimeError as exc:
        refund(db, ledger, "LaTeX 编译失败自动退回")
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    filename = f"{paper.title}-{VERSION_LABELS.get(version, '题目版')}-LaTeX.pdf"
    headers = {"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"}
    return Response(content=content, media_type="application/pdf", headers=headers)
