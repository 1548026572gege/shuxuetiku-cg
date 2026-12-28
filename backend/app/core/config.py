from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


# 是否已覆盖为独立密钥的判定基准（生产环境必须替换）
DEFAULT_AUTH_SECRET = "shuxuetiku-dev-secret"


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
    # 运行环境：dev（本地演示，允许默认密钥）/ prod（生产，默认密钥直接拒绝启动）
    ENV: str = "dev"
    # 登录鉴权：令牌签名密钥（生产环境必须覆盖）与有效期（秒，默认 7 天）
    AUTH_SECRET: str = DEFAULT_AUTH_SECRET
    AUTH_TOKEN_TTL: int = 7 * 24 * 3600
    # PDF 导出：无头浏览器访问自身接口时使用的基础地址
    API_BASE_URL: str = "http://127.0.0.1:8001"
    # Chromium 内核浏览器路径，留空则自动探测 Edge / Chrome
    CHROMIUM_PATH: str = ""
    # KaTeX 静态资源目录，留空则使用前端 node_modules 中的 katex/dist
    KATEX_DIR: str = ""
    # Tectonic 可执行文件路径，留空则按 PATH 与常见安装目录查找
    TECTONIC_PATH: str = ""
    # 全文检索后端：fts5（默认，SQLite FTS5）/ opensearch / auto（OpenSearch 可用时优先，否则 FTS5）
    search_backend: str = "fts5"
    # OpenSearch / Elasticsearch 地址，留空则只使用 FTS5；auto 模式下不可用时自动回退
    opensearch_url: str = ""
    opensearch_index: str = "shuxuetiku_questions"
    opensearch_timeout: float = 5.0

    model_config = SettingsConfigDict(env_file=BASE_DIR / ".env", env_prefix="APP_", extra="ignore")


settings = Settings()
