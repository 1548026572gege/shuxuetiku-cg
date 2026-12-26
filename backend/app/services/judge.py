"""客观题自动判分。

- 单选/多选：提取选项字母比较（多选需完全一致）；
- 填空：对答案做保守的文本归一化后比较，支持标准答案给出多个等价写法（用；分隔）；
- 解答题等无法可靠判定的题型返回 None，由学生自行对照答案评价。
"""

from __future__ import annotations

import re

_CHOICE_LETTER = re.compile(r"[A-E]")
_FILL_SPLIT = re.compile(r"[；;]")

# 归一化时可以直接去掉的 LaTeX 排版命令
_FILL_IGNORE = re.compile(r"\\(?:left|right|!|,|;|:|quad|qquad|displaystyle|limits)\b|\\ ")


def _choice_letters(text: str | None) -> list[str]:
    if not text:
        return []
    return sorted(set(_CHOICE_LETTER.findall(text.upper())))


def normalize_fill(text: str) -> str:
    """填空题答案归一化：去空白/排版符号，统一全半角与分式写法。"""
    s = text.strip()
    s = s.replace("$", "")
    s = _FILL_IGNORE.sub("", s)
    s = s.replace("\\dfrac", "\\frac").replace("\\tfrac", "\\frac")
    s = s.replace("\\cdot", "\\times")
    s = re.sub(r"\s+", "", s)
    for full, half in (("（", "("), ("）", ")"), ("，", ","), ("：", ":"), ("＝", "="), ("＋", "+")):
        s = s.replace(full, half)
    return s.rstrip("。.．").lower()


def judge_answer(question_type: int, standard_answer: str | None, user_answer: str | None) -> bool | None:
    """返回 True/False 表示判定结果，None 表示无法自动判定。"""
    if not user_answer or not user_answer.strip():
        return None

    if question_type in (1, 2):
        standard = _choice_letters(standard_answer)
        given = _choice_letters(user_answer)
        if not standard or not given:
            return None
        return given == standard

    if question_type == 3:
        if not standard_answer:
            return None
        given = normalize_fill(user_answer)
        if not given:
            return None
        variants = {normalize_fill(part) for part in _FILL_SPLIT.split(standard_answer) if part.strip()}
        variants.add(normalize_fill(standard_answer))
        variants.discard("")
        return given in variants

    return None
