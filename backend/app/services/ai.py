"""AI 批改服务：国产大模型接入（用户自带 Key）与解答题评分。

- 只依赖标准库 urllib 调 OpenAI 兼容的 `/chat/completions`；
- 用户 API Key 以 XOR 混淆后入库，仅防肉眼泄露，不是强加密；
- 未配置 Key 时上层接口直接拒绝，不做任何降级调用。
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import urllib.error
import urllib.request

from app.core.config import settings
from app.models.ai import UserAiSetting
from app.models.question import Question

# 四家可选模型商：默认 base_url / model、官方申请入口与三步接入指引
PROVIDERS: list[dict] = [
    {
        "key": "deepseek",
        "name": "DeepSeek",
        "base_url": "https://api.deepseek.com/v1",
        "model": "deepseek-chat",
        "apply_url": "https://platform.deepseek.com/api_keys",
        "docs_url": "https://api-docs.deepseek.com/zh-cn/",
        "steps": [
            "1. 打开 DeepSeek 开放平台注册并登录",
            "2. 在「API keys」页创建密钥并复制",
            "3. 粘贴到下方输入框，点「测试连接」通过后保存",
        ],
    },
    {
        "key": "qwen",
        "name": "通义千问（阿里云百炼）",
        "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "model": "qwen-plus",
        "apply_url": "https://bailian.console.aliyun.com/?apiKey=1",
        "docs_url": "https://help.aliyun.com/zh/model-studio/",
        "steps": [
            "1. 打开阿里云百炼控制台并注册/登录",
            "2. 在「API-KEY」页创建密钥并复制",
            "3. 粘贴到下方输入框，点「测试连接」通过后保存",
        ],
    },
    {
        "key": "kimi",
        "name": "Kimi（月之暗面）",
        "base_url": "https://api.moonshot.cn/v1",
        "model": "moonshot-v1-8k",
        "apply_url": "https://platform.moonshot.cn/console/api-keys",
        "docs_url": "https://platform.moonshot.cn/docs",
        "steps": [
            "1. 打开 Moonshot 开放平台注册并登录",
            "2. 在「API Key 管理」页新建密钥并复制",
            "3. 粘贴到下方输入框，点「测试连接」通过后保存",
        ],
    },
    {
        "key": "custom",
        "name": "自定义（OpenAI 兼容）",
        "base_url": "",
        "model": "",
        "apply_url": "",
        "docs_url": "",
        "steps": [
            "1. 准备任意 OpenAI 兼容服务的地址（到 /v1 为止）",
            "2. 填入服务商提供的模型名与 API Key",
            "3. 点「测试连接」验证可用后保存",
        ],
    },
]

PROVIDER_KEYS = {item["key"] for item in PROVIDERS}


def provider_info(provider: str) -> dict | None:
    for item in PROVIDERS:
        if item["key"] == provider:
            return item
    return None


# ---------------------------------------------------------------- Key 混淆

def _keystream() -> bytes:
    """由 AUTH_SECRET 派生 32 字节密钥流，供逐字节 XOR 使用。"""
    return hashlib.sha256(settings.AUTH_SECRET.encode("utf-8")).digest()


def encrypt_key(raw: str) -> str:
    """XOR 混淆后 base64 存储：仅防肉眼泄露，非强加密（密钥可从配置推导）。"""
    if not raw:
        return ""
    stream = _keystream()
    data = bytes(byte ^ stream[index % len(stream)] for index, byte in enumerate(raw.encode("utf-8")))
    return base64.b64encode(data).decode("ascii")


def decrypt_key(blob: str) -> str:
    if not blob:
        return ""
    stream = _keystream()
    try:
        data = base64.b64decode(blob.encode("ascii"))
    except (ValueError, UnicodeEncodeError):
        return ""
    raw = bytes(byte ^ stream[index % len(stream)] for index, byte in enumerate(data))
    return raw.decode("utf-8", "replace")


def mask_key(raw: str) -> str:
    """前 4 位 + **** + 后 4 位；长度不足 8 位只显示 ****。"""
    if not raw:
        return ""
    if len(raw) < 8:
        return "****"
    return f"{raw[:4]}****{raw[-4:]}"


# ---------------------------------------------------------------- 模型调用

def chat_completion(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict],
    timeout: int = 60,
    max_tokens: int | None = None,
    temperature: float | None = None,
    response_format: dict | None = None,
) -> str:
    """调用 OpenAI 兼容接口，返回首条回复的 content 文本。"""
    url = f"{base_url.rstrip('/')}/chat/completions"
    payload: dict = {"model": model, "messages": messages, "stream": False}
    if max_tokens:
        payload["max_tokens"] = max_tokens
    if temperature is not None:
        payload["temperature"] = temperature
    if response_format:
        payload["response_format"] = response_format
    request = urllib.request.Request(
        url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = json.loads(response.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        raise RuntimeError(f"HTTP {exc.code}：{detail}") from exc
    except (TimeoutError, urllib.error.URLError) as exc:
        reason = getattr(exc, "reason", exc)
        if isinstance(reason, TimeoutError) or "timed out" in str(reason):
            raise RuntimeError("连接超时，请检查网络或 base_url") from exc
        raise RuntimeError(f"网络请求失败：{reason}") from exc
    try:
        return body["choices"][0]["message"]["content"] or ""
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError("模型返回格式异常，请确认 base_url 是否兼容 OpenAI") from exc


def friendly_error(message: str) -> str:
    """把底层报错转成用户能看懂的一句话。"""
    if "超时" in message:
        return "连接超时，请检查网络或 base_url"
    code = 0
    if message.startswith("HTTP "):
        head = message[5:].split("：", 1)[0].strip()
        code = int(head) if head.isdigit() else 0
    if code == 401:
        return "API Key 无效或已过期"
    if code == 403:
        return "API Key 无权访问该模型"
    if code == 404:
        return "接口地址不存在，请检查 base_url（通常以 /v1 结尾）"
    if code == 429:
        return "请求过于频繁或额度不足"
    if code >= 500:
        return f"模型服务暂时不可用（HTTP {code}），请稍后重试或检查 base_url"
    return message if len(message) <= 120 else f"{message[:120]}…"


def test_setting(setting: UserAiSetting) -> tuple[bool, str]:
    """用已保存的配置发一条极短请求，确认 Key 与地址可用。"""
    api_key = decrypt_key(setting.api_key)
    try:
        reply = chat_completion(
            setting.base_url,
            api_key,
            setting.model,
            [{"role": "user", "content": "你好，请只回复 ok"}],
            timeout=20,
            max_tokens=16,
        )
    except RuntimeError as exc:
        return False, friendly_error(str(exc))
    except Exception as exc:  # noqa: BLE001  兜底避免 500
        return False, friendly_error(str(exc))
    return True, f"连接成功，模型回复：{reply.strip()[:40] or '（空）'}"


# ---------------------------------------------------------------- 批改

SYSTEM_PROMPT = (
    "你是资深高考数学阅卷老师，必须按高考「分步赋分」规则评分，而不是只判断对错。\n"
    "\n"
    "评分步骤：\n"
    "1. 以【参考解析】为准，把满分拆成 3—6 个得分点，为每个得分点分配分值，各点分值之和必须等于满分；\n"
    "2. 逐个得分点对照学生作答，判定「完整得分 / 部分得分 / 不得分」，并写明理由；\n"
    "3. 把各得分点的得分相加得到 score，必须体现部分给分，不得只给满分或零分。\n"
    "\n"
    "给分规则：\n"
    "- 答案正确但缺少关键步骤：按缺失步骤扣分，不给满分；\n"
    "- 思路与关键步骤正确、仅计算或书写错误：保留已完成步骤的分；\n"
    "- 只写结论、没有过程：最多给满分的 20%；\n"
    "- 空白、只写「略」「不会」或与题目无关：0 分；\n"
    "- score 必须是各得分点得分的加和，且不超过满分。\n"
    "\n"
    "输出要求：只输出一个 JSON 对象，不要代码块、不要任何前后说明文字。字段为：\n"
    "score：0 到满分之间的数值，允许一位小数；\n"
    "points：得分点数组，每项形如「第 n 步：做法（得 2/2 分）理由」；\n"
    "mistakes：失分原因数组，没有失分时为空数组；\n"
    "suggestion：改进建议，不超过 80 字；\n"
    "analysis：逐步骤点评。\n"
    "题目与答案中的 $...$ 为公式原文，引用时保持原样，不要改写或补全符号。"
)


def _build_messages(question: Question, answer: str, max_score: float) -> list[dict]:
    parts = [
        f"【题干】\n{question.stem}",
        f"【标准答案】\n{question.answer}",
    ]
    # 题库里的标准答案多数只存最终结论，得分点必须结合参考解析，否则只能按「只写结论」判分
    if question.analysis:
        parts.append(f"【参考解析】\n{question.analysis}")
    parts.append(f"【学生作答】\n{answer or '学生未填写'}")
    parts.append(f"【满分】{max_score} 分")
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


def _first_json_object(text: str) -> str | None:
    """从左到右扫描第一个括号配平的 JSON 对象，忽略字符串内的花括号。"""
    start = text.find("{")
    while start != -1:
        depth = 0
        in_string = False
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if in_string:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    in_string = False
                continue
            if char == '"':
                in_string = True
            elif char == "{":
                depth += 1
            elif char == "}":
                depth -= 1
                if depth == 0:
                    return text[start : index + 1]
        start = text.find("{", start + 1)
    return None


def _parse_json(content: str) -> dict | None:
    """剥离代码块与说明文字后解析首个 JSON 对象；容忍尾随逗号，失败返回 None。"""
    text = (content or "").strip()
    if text.startswith("```"):
        lines = text.splitlines()[1:]
        while lines and lines[-1].strip().startswith("```"):
            lines.pop()
        text = "\n".join(lines).strip()
    candidate = _first_json_object(text)
    if candidate is None:
        return None
    for attempt in (candidate, re.sub(r",\s*([}\]])", r"\1", candidate)):
        try:
            data = json.loads(attempt)
        except json.JSONDecodeError:
            continue
        return data if isinstance(data, dict) else None
    return None


def _as_list(value) -> list[str]:
    if isinstance(value, list):
        return [str(item) for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _as_score(value, max_score: float) -> float | None:
    try:
        score = float(value)
    except (TypeError, ValueError):
        return None
    return max(0.0, min(max_score, round(score, 1)))


def grade_answer(
    question: Question,
    answer: str,
    max_score: float | None,
    setting: UserAiSetting,
) -> dict:
    """调用模型批改解答题，返回 score/max_score/points/mistakes/suggestion/analysis。"""
    full_score = float(max_score or question.score or 12)
    messages = _build_messages(question, answer, full_score)
    api_key = decrypt_key(setting.api_key)
    try:
        # 评分要求可复现，温度置 0；要求 JSON 输出可显著降低解析失败率
        content = chat_completion(
            setting.base_url,
            api_key,
            setting.model,
            messages,
            timeout=90,
            temperature=0.0,
            response_format={"type": "json_object"},
        )
    except RuntimeError as exc:
        if not str(exc).startswith("HTTP 400"):
            raise
        # 部分 OpenAI 兼容接口不支持 response_format，退回普通调用
        content = chat_completion(
            setting.base_url, api_key, setting.model, messages, timeout=90, temperature=0.0
        )
    data = _parse_json(content)
    if data is None:
        # 解析失败：把原文放进 analysis，分数留空由教师人工判定
        return {
            "score": None,
            "max_score": full_score,
            "points": [],
            "mistakes": [],
            "suggestion": "",
            "analysis": content,
        }
    return {
        "score": _as_score(data.get("score"), full_score),
        "max_score": full_score,
        "points": _as_list(data.get("points")),
        "mistakes": _as_list(data.get("mistakes")),
        "suggestion": str(data.get("suggestion") or ""),
        "analysis": str(data.get("analysis") or ""),
    }


# ---------------------------------------------------------------- 分步解析与变式题

SOLVE_PROMPT = (
    "你是资深高考数学教师，按高考评分标准给出分步解析：先点明思路，再分步推导，"
    "公式用 $...$，不要编造条件。"
    "若题目给了标准答案，推导过程必须与之一致；只输出解析正文，不要输出多余说明。"
)

VARIANT_PROMPT = (
    "你是资深高考数学命题教师，负责基于母题生成变式题。"
    "保持考点与结构不变，只换数字或设问角度，不要与母题完全相同。"
    "只输出 JSON 数组，不要输出解释文字。"
    "每项字段为 stem（题干）、options（选择题为 4 个选项，每项 {key, text}，否则省略）、"
    "answer（答案）、analysis（解析）。公式用 $...$ 包裹。"
)


def _strip_code_fence(text: str) -> str:
    """剥离模型偶尔包裹的 ``` 代码块标记，返回正文。"""
    value = (text or "").strip()
    if not value.startswith("```"):
        return value
    lines = value.splitlines()[1:]
    while lines and lines[-1].strip().startswith("```"):
        lines.pop()
    cleaned = "\n".join(lines).strip()
    return cleaned or value


def _question_parts(question: Question) -> list[str]:
    parts = [f"【题干】\n{question.stem}"]
    if question.options:
        options = "；".join(
            f"{str(item.get('key') or '')}. {str(item.get('text') or '')}"
            for item in question.options
        )
        parts.append(f"【选项】\n{options}")
    return parts


def solve_question(question: Question, setting: UserAiSetting) -> str:
    """生成分步解析，返回纯文本（已剥离代码块标记）。"""
    parts = _question_parts(question)
    if question.answer:
        parts.append(f"【标准答案】\n{question.answer}\n请让推导过程与上述答案一致。")
    parts.append("请给出分步解析，先点明思路，再分步推导。")
    content = chat_completion(
        setting.base_url,
        decrypt_key(setting.api_key),
        setting.model,
        [
            {"role": "system", "content": SOLVE_PROMPT},
            {"role": "user", "content": "\n\n".join(parts)},
        ],
        timeout=120,
    )
    return _strip_code_fence(content)


def _variant_options(value) -> list[dict] | None:
    """把模型给的选项统一成 [{key, text}]；兼容「A. xxx」字符串写法。"""
    if not isinstance(value, list):
        return None
    result: list[dict] = []
    for index, item in enumerate(value):
        key = chr(65 + index) if index < 26 else str(index + 1)
        if isinstance(item, dict):
            key = str(item.get("key") or key).strip() or key
            text = str(item.get("text") or "").strip()
        else:
            text = str(item or "").strip()
            for prefix in (f"{key}.", f"{key}、", f"{key}．", f"{key}:"):
                if text.startswith(prefix):
                    text = text[len(prefix):].strip()
                    break
        if text:
            result.append({"key": key, "text": text})
    return result or None


def _parse_variant_json(content: str) -> list[dict]:
    """从模型输出中解析变式题数组，失败返回空列表。"""
    text = _strip_code_fence(content)
    start, end = text.find("["), text.rfind("]")
    if start == -1 or end <= start:
        return []
    try:
        data = json.loads(text[start : end + 1])
    except json.JSONDecodeError:
        return []
    if not isinstance(data, list):
        return []
    items: list[dict] = []
    for row in data:
        if not isinstance(row, dict):
            continue
        stem = str(row.get("stem") or "").strip()
        if not stem:
            continue
        items.append(
            {
                "stem": stem,
                "options": _variant_options(row.get("options")),
                "answer": str(row.get("answer") or "").strip(),
                "analysis": str(row.get("analysis") or "").strip(),
            }
        )
    return items


def generate_variant(question: Question, count: int, setting: UserAiSetting) -> list[dict]:
    """生成 1—3 道变式题；模型输出无法解析时抛 RuntimeError 由上层转可读提示。"""
    total = max(1, min(3, int(count or 1)))
    parts = _question_parts(question)
    if question.answer:
        parts.append(f"【标准答案】\n{question.answer}")
    parts.append(
        f"【要求】请生成 {total} 道变式题，以 JSON 数组输出；"
        "选择题给出 4 个选项（key 为 A/B/C/D），非选择题不要给 options。"
    )
    content = chat_completion(
        setting.base_url,
        decrypt_key(setting.api_key),
        setting.model,
        [
            {"role": "system", "content": VARIANT_PROMPT},
            {"role": "user", "content": "\n\n".join(parts)},
        ],
        timeout=120,
    )
    items = _parse_variant_json(content)
    if not items:
        raise RuntimeError("模型返回的变式题格式不正确（未能解析出 JSON 数组），请稍后重试")
    return items[:total]
