"""调用本机 Chromium 内核浏览器，将试卷 HTML 打印为 PDF。"""

import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.core.config import settings

_CANDIDATES = [
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/usr/bin/google-chrome",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
]

# 命令名兜底：PATH 里能找到时按名字取，覆盖非标准安装路径（Homebrew、snap 等）
_COMMANDS = ("google-chrome", "chrome", "chromium", "chromium-browser", "msedge")


def chromium_path() -> str | None:
    if settings.CHROMIUM_PATH and Path(settings.CHROMIUM_PATH).exists():
        return settings.CHROMIUM_PATH
    env_path = os.environ.get("CHROMIUM_PATH")
    if env_path and Path(env_path).exists():
        return env_path
    for candidate in _CANDIDATES:
        if Path(candidate).exists():
            return candidate
    for command in _COMMANDS:
        found = shutil.which(command)
        if found:
            return found
    return None


def html_to_pdf(url: str) -> bytes:
    browser = chromium_path()
    if browser is None:
        raise RuntimeError("未找到可用的 Chromium 内核浏览器，无法在服务端生成 PDF，请使用网页版打印功能")

    with tempfile.TemporaryDirectory() as tmp_dir:
        output = Path(tmp_dir) / "paper.pdf"
        command = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            "--no-first-run",
            "--disable-extensions",
            "--hide-scrollbars",
            "--run-all-compositor-stages-before-draw",
            "--virtual-time-budget=8000",
            "--no-pdf-header-footer",
            f"--print-to-pdf={output}",
            url,
        ]
        try:
            result = subprocess.run(command, capture_output=True, timeout=120)
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("PDF 生成超时，请稍后重试") from exc

        if not output.exists() or output.stat().st_size == 0:
            message = (result.stderr or b"").decode("utf-8", errors="ignore").strip()
            raise RuntimeError(f"PDF 生成失败：{message[:300] or '未知错误'}")
        return output.read_bytes()
