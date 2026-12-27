from fastapi import APIRouter

from app.api.v1.endpoints import (
    ai,
    analytics,
    audits,
    auth,
    billing,
    classroom,
    exams,
    grading,
    home,
    importer,
    knowledge,
    learning,
    lessons,
    meta,
    paper_custom,
    papers,
    quality,
    questions,
    recommend,
    schools,
    search,
    stats,
    topics,
    tracing,
    uploads,
)

api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["登录鉴权"])
api_router.include_router(billing.router, prefix="/billing", tags=["套餐与额度"])
api_router.include_router(meta.router, prefix="/meta", tags=["元数据"])
api_router.include_router(home.router, prefix="/home", tags=["首页"])
api_router.include_router(questions.router, prefix="/questions", tags=["题库检索"])
api_router.include_router(search.router, prefix="/search", tags=["检索后端"])
api_router.include_router(knowledge.router, prefix="/knowledge-points", tags=["知识体系"])
api_router.include_router(topics.router, prefix="/topics", tags=["题型专题"])
api_router.include_router(lessons.router, prefix="/lessons", tags=["专题课程"])
api_router.include_router(paper_custom.router, prefix="/papers", tags=["组卷与导出"])
api_router.include_router(papers.router, prefix="/papers", tags=["真题卷库"])
api_router.include_router(learning.wrong_router, prefix="/wrong-questions", tags=["错题本"])
api_router.include_router(learning.favorite_router, prefix="/favorites", tags=["收藏"])
api_router.include_router(learning.answer_router, prefix="/answers", tags=["作答记录"])
api_router.include_router(learning.plan_router, prefix="/study-plans", tags=["学习计划"])
api_router.include_router(stats.router, prefix="/stats", tags=["学习统计"])
api_router.include_router(quality.router, prefix="/quality", tags=["质量看板"])
api_router.include_router(analytics.router, prefix="/analytics", tags=["数据看板"])
api_router.include_router(recommend.router, prefix="/recommend", tags=["智能推荐"])
api_router.include_router(tracing.router, prefix="/tracing", tags=["知识追踪"])
api_router.include_router(exams.router, prefix="/exams", tags=["整卷模拟"])
api_router.include_router(audits.router, tags=["内容审核与版本"])
api_router.include_router(ai.router, tags=["AI 批改"])
api_router.include_router(grading.router, tags=["教师批改"])
api_router.include_router(classroom.router, tags=["班级作业"])
api_router.include_router(schools.router, tags=["校本题库"])
api_router.include_router(importer.router, tags=["在线导入"])
api_router.include_router(uploads.router, tags=["上传"])
