from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    """全局配置，可通过 backend/.env 覆盖，变量前缀 APP_。"""

    APP_NAME: str = "高考数学题库 API"
    API_PREFIX: str = "/api"
    VERSION: str = "0.1.0"
    DATABASE_URL: str = f"sqlite:///{(DATA_DIR / 'shuxuetiku.db').as_posix()}"
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    SEED_ON_STARTUP: bool = True
    # 未接入登录体系前使用的演示用户
    DEMO_USER_ID: int = 1
    # PDF 导出：无头浏览器访问自身接口时使用的基础地址
    API_BASE_URL: str = "http://127.0.0.1:8001"
    # Chromium 内核浏览器路径，留空则自动探测 Edge / Chrome
    CHROMIUM_PATH: str = ""
    # KaTeX 静态资源目录，留空则使用前端 node_modules 中的 katex/dist
    KATEX_DIR: str = ""

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_prefix="APP_", extra="ignore")


settings = Settings()
