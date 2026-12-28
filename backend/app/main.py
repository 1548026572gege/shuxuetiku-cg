from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

import app.models  # noqa: F401  确保模型注册到 metadata
from app.api.v1.router import api_router
from app.core.config import BASE_DIR, settings
from app.core.security import check_security_settings
from app.db.base import Base, engine
from app.db.init_db import init_db
from app.db.migrations import run_migrations


@asynccontextmanager
async def lifespan(_: FastAPI):
    check_security_settings()
    Base.metadata.create_all(bind=engine)
    if settings.SEED_ON_STARTUP:
        init_db()
    run_migrations()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.VERSION,
    description="以高考真题为核心的结构化数学题库服务",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    # 桌面端（Electron 随机端口）与安卓端（Capacitor 本地域）来源不固定，按正则放行本机来源
    allow_origin_regex=r"^(https?://(localhost|127\.0\.0\.1)(:\d+)?|capacitor://localhost|ionic://localhost)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.API_PREFIX)

# 试卷 PDF 导出所需 KaTeX 资源（优先使用后端内置副本，缺失时回退前端依赖）
def _resolve_katex_dir() -> Path:
    if settings.KATEX_DIR:
        return Path(settings.KATEX_DIR)
    bundled = BASE_DIR / "app" / "static" / "katex"
    if bundled.exists():
        return bundled
    return BASE_DIR.parent / "frontend" / "node_modules" / "katex" / "dist"


katex_dir = _resolve_katex_dir()
if katex_dir.exists():
    app.mount("/static/katex", StaticFiles(directory=str(katex_dir)), name="katex")

# 题目配图（TikZ 预渲染 SVG）
figures_dir = BASE_DIR / "app" / "static" / "figures"
figures_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static/figures", StaticFiles(directory=str(figures_dir)), name="figures")

# 学生上传的作答图片（压缩后的 JPEG，目录不入 Git）
uploads_dir = BASE_DIR / "app" / "static" / "uploads"
uploads_dir.mkdir(parents=True, exist_ok=True)
app.mount("/static/uploads", StaticFiles(directory=str(uploads_dir)), name="uploads")


@app.get("/api/health", tags=["系统"], summary="健康检查")
def health() -> dict:
    return {"status": "ok", "app": settings.APP_NAME, "version": settings.VERSION}
