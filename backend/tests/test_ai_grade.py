"""AI 批改单元测试：解析鲁棒性、按步赋分提示词与调用参数。

不访问网络：所有用例都用 monkeypatch 替换 `app.services.ai.chat_completion`。
"""

from __future__ import annotations

import json

import pytest

import app.models  # noqa: F401  注册全部模型，避免关系解析失败
from app.models.ai import UserAiSetting
from app.models.question import Question
from app.services import ai


def make_question() -> Question:
    return Question(
        code="T-AI-1",
        stem="已知 $f(x)=x^2$，求 $f'(x)$。",
        answer="由 $f(x)=x^2$ 得 $f'(x)=2x$。",
        analysis="求导公式 $(x^n)'=nx^{n-1}$，代入 $n=2$ 得 $f'(x)=2x$。",
        question_type=4,
        difficulty=2,
        score=12,
        status=2,
        origin="模拟",
    )


def make_setting() -> UserAiSetting:
    return UserAiSetting(
        provider="deepseek",
        base_url="https://api.deepseek.com/v1",
        model="deepseek-chat",
        api_key=ai.encrypt_key("sk-test"),
    )


GOOD_JSON = {
    "score": 9,
    "points": ["第 1 步：求导公式（得 6/6 分）", "第 2 步：代入整理（得 3/6 分）缺少化简"],
    "mistakes": ["未化简结果"],
    "suggestion": "补全化简步骤",
    "analysis": "思路正确，末步不完整。",
}


# ---------------------------------------------------------------- 解析


def test_parse_json_plain():
    assert ai._parse_json(json.dumps(GOOD_JSON, ensure_ascii=False))["score"] == 9


def test_parse_json_code_fence():
    text = "```json\n" + json.dumps(GOOD_JSON, ensure_ascii=False) + "\n```"
    assert ai._parse_json(text)["score"] == 9


def test_parse_json_with_surrounding_text():
    text = "以下是我的评分结果：\n" + json.dumps(GOOD_JSON, ensure_ascii=False) + "\n希望有帮助。"
    assert ai._parse_json(text)["points"][0].startswith("第 1 步")


def test_parse_json_trailing_comma():
    text = '{"score": 7, "points": ["第 1 步：得 7/12 分"], "mistakes": [],}'
    assert ai._parse_json(text)["score"] == 7


def test_parse_json_brace_inside_string():
    text = '{"score": 5, "analysis": "集合 {1,2} 写对了 {但缺步骤}", "points": []}'
    assert ai._parse_json(text)["analysis"] == "集合 {1,2} 写对了 {但缺步骤}"


def test_parse_json_invalid_returns_none():
    assert ai._parse_json("模型拒绝了本次请求") is None
    assert ai._parse_json("[1, 2, 3]") is None
    assert ai._parse_json("") is None


def test_as_score_clamps():
    assert ai._as_score(15, 12) == 12
    assert ai._as_score(-3, 12) == 0
    assert ai._as_score("8.6", 12) == 8.6
    assert ai._as_score("缺考", 12) is None


def test_prompt_requires_step_scoring():
    """提示词必须明确按得分点拆解、允许部分给分、只输出 JSON。"""
    assert "得分点" in ai.SYSTEM_PROMPT
    assert "部分" in ai.SYSTEM_PROMPT
    assert "只输出" in ai.SYSTEM_PROMPT and "JSON" in ai.SYSTEM_PROMPT


# ---------------------------------------------------------------- 批改


def test_grade_answer_parses_partial_score(monkeypatch):
    captured: dict = {}

    def fake_call(base_url, api_key, model, messages, **kwargs):
        captured["messages"] = messages
        captured["kwargs"] = kwargs
        return json.dumps(GOOD_JSON, ensure_ascii=False)

    monkeypatch.setattr(ai, "chat_completion", fake_call)
    result = ai.grade_answer(make_question(), "只写了求导公式", 12, make_setting())

    assert result["score"] == 9
    assert result["max_score"] == 12
    assert len(result["points"]) == 2
    assert result["mistakes"] == ["未化简结果"]
    # 评分要可复现，并显式要求 JSON 输出
    assert captured["kwargs"]["temperature"] == 0.0
    assert captured["kwargs"]["response_format"] == {"type": "json_object"}
    assert captured["messages"][0]["role"] == "system"
    assert "【学生作答】" in captured["messages"][1]["content"]
    # 题库标准答案多为最终结论，得分点必须由参考解析提供
    assert "【参考解析】" in captured["messages"][1]["content"]


def test_grade_answer_unparsable_keeps_raw_text(monkeypatch):
    monkeypatch.setattr(ai, "chat_completion", lambda *args, **kwargs: "抱歉，我无法评分。")
    result = ai.grade_answer(make_question(), "略", 12, make_setting())

    assert result["score"] is None
    assert result["points"] == []
    assert result["analysis"] == "抱歉，我无法评分。"


def test_grade_answer_retries_without_response_format(monkeypatch):
    """不支持 response_format 的接口会返回 HTTP 400，应退化为普通调用而不是直接失败。"""
    calls: list[dict] = []

    def fake_call(base_url, api_key, model, messages, **kwargs):
        calls.append(kwargs)
        if "response_format" in kwargs:
            raise RuntimeError("HTTP 400：response_format is not supported")
        return json.dumps(GOOD_JSON, ensure_ascii=False)

    monkeypatch.setattr(ai, "chat_completion", fake_call)
    result = ai.grade_answer(make_question(), "只写了求导公式", 12, make_setting())

    assert len(calls) == 2
    assert result["score"] == 9


def test_grade_answer_other_error_propagates(monkeypatch):
    def fake_call(*args, **kwargs):
        raise RuntimeError("HTTP 401：invalid api key")

    monkeypatch.setattr(ai, "chat_completion", fake_call)
    with pytest.raises(RuntimeError):
        ai.grade_answer(make_question(), "略", 12, make_setting())
