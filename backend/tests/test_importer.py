"""LaTeX 在线导入：重复文本幂等跳过、教师权限。"""

from __future__ import annotations

SAMPLE_TEX = r"""
\chapter{2099 年全国卷}
\section{一、选择题}
\begin{problem}
已知 $1+1=2$，则 $2+2$ 的值等于（　）
A．2 B．3 C．4 D．5
\end{problem}
\begin{answer}
C
\end{answer}
"""


def test_duplicate_import_is_skipped(client, teacher_token, auth):
    first = client.post(
        "/api/imports", json={"content": SAMPLE_TEX, "filename": "pytest_import.tex"},
        headers=auth(teacher_token),
    )
    assert first.status_code == 200, first.text
    first_batch = first.json()
    committed = client.post(
        f"/api/imports/{first_batch['id']}/commit", headers=auth(teacher_token)
    )
    assert committed.status_code == 200, committed.text
    assert committed.json()["imported"] == 1

    # 同一段文本再次导入：解析阶段即标记跳过，确认导入不会新增题目
    second = client.post(
        "/api/imports", json={"content": SAMPLE_TEX, "filename": "pytest_import.tex"},
        headers=auth(teacher_token),
    )
    assert second.status_code == 200, second.text
    second_batch = second.json()
    assert second_batch["skipped"] == 1
    again = client.post(
        f"/api/imports/{second_batch['id']}/commit", headers=auth(teacher_token)
    )
    assert again.status_code == 200, again.text
    assert again.json()["imported"] == 0
    # 重复条目在解析阶段已标记跳过，确认导入不会再新增题目
    detail = client.get(f"/api/imports/{second_batch['id']}", headers=auth(teacher_token)).json()
    assert [item["status"] for item in detail["items"]] == ["skipped"]


def test_student_cannot_import(client, student_token, auth):
    resp = client.post(
        "/api/imports", json={"content": SAMPLE_TEX}, headers=auth(student_token)
    )
    assert resp.status_code == 403
