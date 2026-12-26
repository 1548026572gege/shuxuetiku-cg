"""作答图片上传：前端把图片压缩成 JPEG dataURL 后用 JSON 提交，后端解码落盘。

不新增依赖、不走 multipart：请求体为 `{data_url}`，校验类型前缀与解码后体积（≤3MB），
存到 `app/static/uploads/answers/{user_id}/{uuid}.jpg`，返回 `/static/uploads/...` 相对 URL。
"""

from __future__ import annotations

import base64
import binascii
import re
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.api.deps import require_user_id
from app.core.config import BASE_DIR

router = APIRouter()

# 允许的图片类型（前端统一压成 JPEG，同时兼容 PNG/WebP）
DATA_URL_PATTERN = re.compile(r"^data:image/(jpeg|png|webp);base64,", re.IGNORECASE)
# 单张图片解码后的体积上限
MAX_IMAGE_BYTES = 3 * 1024 * 1024
# 作答图片存放目录（不入 Git，需随库一起备份）
UPLOAD_DIR = BASE_DIR / "app" / "static" / "uploads" / "answers"


class AnswerImageIn(BaseModel):
    data_url: str


class AnswerImageOut(BaseModel):
    url: str


@router.post(
    "/uploads/answer-image", response_model=AnswerImageOut, summary="上传解答题作答图片"
)
def upload_answer_image(
    payload: AnswerImageIn,
    user_id: int = Depends(require_user_id),
) -> AnswerImageOut:
    data_url = (payload.data_url or "").strip()
    match = DATA_URL_PATTERN.match(data_url)
    if match is None:
        raise HTTPException(
            status_code=400, detail="图片格式不支持，仅接受 JPEG/PNG/WebP 的 base64 dataURL"
        )
    try:
        raw = base64.b64decode(data_url[match.end():], validate=True)
    except (binascii.Error, ValueError) as exc:
        raise HTTPException(status_code=400, detail="图片数据不是合法的 base64") from exc
    if not raw:
        raise HTTPException(status_code=400, detail="图片数据为空")
    if len(raw) > MAX_IMAGE_BYTES:
        raise HTTPException(status_code=413, detail="图片超过 3MB 上限，请压缩后再上传")

    target_dir = UPLOAD_DIR / str(user_id)
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}.jpg"
    (target_dir / filename).write_bytes(raw)
    return AnswerImageOut(url=f"/static/uploads/answers/{user_id}/{filename}")
