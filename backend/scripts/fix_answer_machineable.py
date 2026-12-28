"""把客观题答案改成可机判的形式。

判分逻辑（`app.services.judge`）只认三件事：选择题答案里的 A—E 字母、填空题答案的文本、
其余题型不判。盘点结果见 `scripts/audit_answer_machineable.py`，本脚本按下面的顺序修：

1. 选择题没有选项：几乎都是填空题被标成单选，改题型为填空（3），并同步试卷项题型；
   选项为图片但配图缺失的题（如 1986-广东卷理-25）不动，留给原卷核对。
2. 选择题答案写成了选项原文：答案文本与唯一选项一致时换成该选项字母。
3. 选择题答案是「见解析」：解析结尾一般有「故选 D」「答案为 C」等结论，取最后一处字母；
   只处理单选，多选涉及多个字母，一律留人工。
4. 仍拿不到答案的题：找同题干同题型、答案可机判的另一道题照抄答案（真题常见同一题被
   两套卷收录），照抄的选择题答案还要落在本题的选项里。
5. 剩下的记入例外清单，打印题号供对照原卷补齐；脚本不猜答案。

每次写入都留一版 question_version 快照。

用法：
    python scripts/fix_answer_machineable.py            # 预览
    python scripts/fix_answer_machineable.py --apply    # 写库
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.paper import PaperItem  # noqa: E402
from app.models.question import Question, QuestionFigure  # noqa: E402
from app.services.audit import add_version  # noqa: E402
from app.services.judge import normalize_fill  # noqa: E402
from audit_answer_machineable import (  # noqa: E402
    CHOICE_TYPES,
    FILL_TYPE,
    LETTER,
    PLACEHOLDERS,
    PUBLISHED,
    classify_issue,
    match_option,
    option_texts,
)

# 解析结尾常见结论：「故选 D」「因此选 A」「答案为 C」「对应选项 B」「错误的是 D」
CONCLUSION = re.compile(
    r"(?:故|因此|所以|因而|从而)?\s*(?:应)?选(?:择)?\s*[:：]?\s*([A-E])(?![A-Za-z])"
    r"|答案(?:应)?(?:为|是)\s*[:：]?\s*([A-E])(?![A-Za-z])"
    r"|正确(?:的)?(?:结论|答案|选项)(?:应)?(?:为|是)\s*([A-E])(?![A-Za-z])"
    r"|对应选项\s*[:：]?\s*([A-E])(?![A-Za-z])"
    r"|错误的是\s*([A-E])(?![A-Za-z])"
)
# 解析里明确说源卷没有正确选项的题：不猜答案，留例外
NO_RIGHT_OPTION = re.compile(r"(?:无|没有|不存在)(?:可选的)?正确选项|四个选项均(?:不成立|不正确)|均不正确")
# 选项是图片但配图缺失，无法判断答案与选项是否匹配
NO_OPTION_EXCEPTIONS = {
    "1986-广东卷理-25": "选项为图片且原图缺失（五选项题，答案为 E），待补图",
}
# 源卷本身有缺陷、暂无法给出机判答案的题：保留原答案，脚本只打印提示
SOURCE_DEFECT_EXCEPTIONS = {
    "1987-广东卷理-17": "源卷四项均不是充分条件，无正确选项",
    "1987-广东卷理-21": "源卷四项均必要而不充分，无正确选项",
    "1993-全国卷文-16": "源卷题面无正确选项",
    "1993-全国卷理-16": "源卷题面无正确选项",
    "2003-河南-05": "源卷题面无正确选项",
    "2003-粤桂-10": "源卷无正确选项（原答案与题面矛盾）",
    "2006-山东卷理-10": "源卷展开式无常数项，四项均不正确",
    "2010-天津卷文-03": "源卷题面与选项矛盾，无正确选项",
}
# 题干里没有留下答案花括号的填空题，按解析结论人工核对后的答案
MANUAL_ANSWERS = {
    "2005-山东卷理-13": "$\\frac{3}{2}$",
    "2005-山东卷理-14": "$\\sqrt{2}$",
    "2005-山东卷理-15": "$(2,3)$",
    "2005-山东卷理-16": "③④",
    "2006-陕西卷文-14": "$60$",
    "2006-陕西卷文-15": "$1320$",
    "2006-陕西卷文-16": "$3R$",
    "2007-四川卷理-13": "$1$",
    "2007-四川卷理-14": "$\\frac{\\pi}{6}$",
    "2007-四川卷理-15": "$x=\\frac{3}{2}$",
    "2007-四川卷理-16": "①④",
    "2007-浙江卷文-11": "$[0,1)$",
    "2007-浙江卷文-12": "$-\\frac{24}{25}$",
    "2007-浙江卷文-13": "$50$",
    "2007-浙江卷文-14": "$-\\frac{5}{3}$",
    "2007-浙江卷文-15": "$5x+y-2=0$",
    "2008-江苏-01": "$10$",
    "2008-江苏-02": "$\\frac{1}{12}$",
    "2008-江苏-03": "$1$",
    "2008-江苏-04": "$6$",
    "2008-江苏-05": "$7$",
    "2008-江苏-06": "$\\frac{\\pi}{16}$",
    "2008-江苏-07": "$6.42$",
    "2008-江苏-08": "$\\ln 2-1$",
    "2008-江苏-09": "$\\frac{1}{c}-\\frac{1}{b}$",
    "2008-江苏-10": "$\\frac{n(n-1)}{2}+3$",
    "2008-江苏-11": "$3$",
    "2008-江苏-12": "$\\frac{\\sqrt{2}}{2}$",
    "2008-江苏-13": "$2\\sqrt{2}$",
    "2008-江苏-14": "$4$",
    "2011-福建卷文-13": "$1$",
    "2011-福建卷文-14": "$2$",
    "2011-福建卷文-15": "$\\sqrt{2}$",
    "2011-福建卷文-16": "$\\frac{\\sqrt{5}-1}{2}$",
    "2012-陕西卷理-11": (
        "$1+\\frac{1}{2^{2}}+\\frac{1}{3^{2}}+\\frac{1}{4^{2}}+\\frac{1}{5^{2}}"
        "+\\frac{1}{6^{2}}<\\frac{11}{6}$"
    ),
    "2012-陕西卷理-12": "$1$",
    "2012-陕西卷理-14": "$2$",
    "2014-安徽卷理-15": "②④",
    "2014-天津卷文-11": "$-4$",
    "2014-天津卷文-12": "$(-\\infty,0)$",
    "2014-天津卷文-13": "$2$",
    "2014-天津卷文-14": "$(1,2)$",
    "2015-安徽卷理-15": "①③④⑤",
    "2021-天津-10": "$4-\\mathrm{i}$",
    "2021-天津-11": "$160$",
    "2021-天津-12": "$\\sqrt{3}$",
    "2021-天津-13": "$2\\sqrt{2}$",
    "2021-天津-14": "$\\frac{1}{3}$；$\\frac{7}{27}$",
    "2021-天津-15": "$1$；$\\frac{11}{20}$",
}
# 花括号里是答案的判据：圈码序号，或一对以上的 $（数学式子）
CIRCLED = "①②③④⑤⑥⑦⑧⑨"
# 填空题题干里的空位标记
BLANK = "＿_□"
# 答案花括号后面最多允许多少字说明（如「（配图见原卷）」）
BRACE_TAIL_MAX = 30


def _norm_stem(stem: str | None) -> str:
    return re.sub(r"\s+", "", stem or "")


def _letter_of(text: str | None) -> str:
    """取文本里最后出现的结论字母。"""
    found = [group for match in CONCLUSION.finditer(text or "") for group in match.groups() if group]
    return found[-1] if found else ""


def _machineable(question: Question) -> bool:
    """答案是否已可机判：选择题有字母，填空题非占位。"""
    answer = (question.answer or "").strip()
    if not answer:
        return False
    if question.question_type in CHOICE_TYPES:
        return bool(LETTER.search(answer.upper()))
    if question.question_type == FILL_TYPE:
        return not any(word in answer for word in PLACEHOLDERS)
    return False


def _in_options(letter: str, options: list | None) -> bool:
    keys = {
        str(option.get("key") or chr(ord("A") + index)).upper()
        for index, option in enumerate(options or [])
        if isinstance(option, dict)
    }
    return not keys or letter.upper() in keys


def _brace_groups(text: str) -> list[tuple[int, int, str]]:
    """扫出顶层花括号（跳过 \\{ \\} 这类转义），返回 (起, 止, 内容)。"""
    out: list[tuple[int, int, str]] = []
    depth = 0
    start = 0
    index = 0
    while index < len(text):
        char = text[index]
        if char == "\\" and index + 1 < len(text):
            index += 2
            continue
        if char == "{":
            if depth == 0:
                start = index
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                out.append((start, index + 1, text[start + 1:index]))
        index += 1
    return out


def brace_answer(stem: str | None) -> tuple[str, str] | None:
    """题干末尾残留的答案花括号（如「…是＿＿＿. {$\\frac{\\pi}{4}$}」）回填为答案。

    只认最后一个花括号，且它后面几乎没有正文、花括号内是数学式子或圈码序号，
    前面 40 字内出现空位标记，避免把题干正常的集合写法当成答案。
    """
    text = (stem or "").rstrip()
    groups = _brace_groups(text)
    if not groups:
        return None
    start, end, content = groups[-1]
    tail = text[end:]
    if "$" in tail or len(tail) > BRACE_TAIL_MAX:
        return None
    if content.count("$") < 2 and not any(char in CIRCLED for char in content):
        return None
    head = text[:start]
    if not any(char in BLANK for char in head[-40:]):
        return None
    return content.strip(), f"{head.rstrip()}{tail}".strip()



def main() -> int:
    parser = argparse.ArgumentParser(description="修正客观题答案，使其可机判")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    args = parser.parse_args()

    with SessionLocal() as db:
        figures: dict[int, list[str]] = {}
        for question_id, url in db.execute(
            select(QuestionFigure.question_id, QuestionFigure.url)
        ).all():
            figures.setdefault(question_id, []).append(url)

        questions = db.execute(
            select(Question).where(Question.status == PUBLISHED).order_by(Question.id)
        ).scalars().all()

        # 同题干同题型的可用答案，用于第 4 步照抄
        twins: dict[tuple[str, int], list[Question]] = {}
        for question in questions:
            if _machineable(question):
                twins.setdefault((_norm_stem(question.stem), question.question_type), []).append(question)

        planned: list[dict] = []
        skipped: list[tuple[str, str]] = []

        def plan(question: Question, note: str, answer: str | None = None,
                 new_type: int | None = None, stem: str | None = None) -> None:
            planned.append(
                {"question": question, "note": note, "answer": answer, "type": new_type, "stem": stem}
            )

        for question in questions:
            if question.code in SOURCE_DEFECT_EXCEPTIONS:
                skipped.append((question.code, SOURCE_DEFECT_EXCEPTIONS[question.code]))
                continue
            hit = classify_issue(question, figures.get(question.id, []))
            if hit is None:
                continue
            kind, reason = hit

            # 1. 选择题没有选项：填空题被标成了单选
            if kind == "choice_no_options":
                if question.code in NO_OPTION_EXCEPTIONS:
                    skipped.append((question.code, NO_OPTION_EXCEPTIONS[question.code]))
                    continue
                plan(question, "无选项的选择题改为填空", new_type=FILL_TYPE)
                continue

            # 2. 答案写成选项原文
            if kind == "choice_answer_text" and reason.startswith("matched:"):
                plan(question, "答案改为选项字母", answer=reason.split(":", 1)[1])
                continue

            # 3. 解析结尾有结论字母
            if kind == "choice_answer_text":
                letter = _letter_of(question.analysis) if question.question_type == 1 else ""
                if letter and _in_options(letter, question.options):
                    plan(question, "按解析结论补答案字母", answer=letter)
                    continue
                if NO_RIGHT_OPTION.search(question.analysis or ""):
                    skipped.append((question.code, "解析说明源卷无正确选项"))
                    continue

            # 4. 已人工核对过答案的填空题
            if question.code in MANUAL_ANSWERS:
                plan(question, "按解析结论核对后补答案", answer=MANUAL_ANSWERS[question.code])
                continue

            # 5. 题干末尾残留答案花括号：回填答案并清掉题干里的花括号
            if kind == "fill_placeholder":
                got = brace_answer(question.stem)
                if got:
                    plan(question, "回填题干花括号里的答案并清理题干", answer=got[0], stem=got[1])
                    continue

            # 6. 同题干照抄
            twin = next(
                (
                    item
                    for item in twins.get((_norm_stem(question.stem), question.question_type), [])
                    if item.id != question.id
                ),
                None,
            )
            if twin is not None:
                answer = (twin.answer or "").strip()
                if question.question_type in CHOICE_TYPES:
                    if LETTER.search(answer.upper()) and _in_options(answer, question.options):
                        plan(question, f"照抄同题干 {twin.code} 的答案", answer=answer)
                        continue
                elif not any(word in answer for word in PLACEHOLDERS):
                    plan(question, f"照抄同题干 {twin.code} 的答案", answer=answer)
                    continue

            skipped.append((question.code, f"{kind}：未找到可确定答案"))

        for item in planned:
            question = item["question"]
            before = f"题型 {question.question_type}，答案 {question.answer!r}"
            changes = []
            if item["type"] is not None:
                changes.append(f"题型 {question.question_type}->{item['type']}")
            if item["answer"] is not None:
                changes.append(f"答案 {question.answer!r}->{item['answer']!r}")
            if item["stem"] is not None:
                changes.append(f"题干尾部 …{question.stem[-30:]!r}->…{item['stem'][-30:]!r}")
            print(f"[{question.id}] {question.code}：{'，'.join(changes)}（{item['note']}；原 {before}）")
            if args.apply:
                if item["type"] is not None:
                    question.question_type = item["type"]
                    for paper_item in db.scalars(
                        select(PaperItem).where(PaperItem.question_id == question.id)
                    ).all():
                        if paper_item.question_type != item["type"]:
                            paper_item.question_type = item["type"]
                if item["answer"] is not None:
                    question.answer = item["answer"]
                if item["stem"] is not None:
                    question.stem = item["stem"]
                add_version(db, question, None, f"答案可机判整改：{item['note']}")


        if skipped:
            print(f"\n仍需人工处理 {len(skipped)} 道：")
            for code, reason in skipped:
                print(f"  {code}  {reason}")

        if args.apply:
            db.commit()
            print(f"\n已写入 {len(planned)} 道")
        else:
            print(f"\n预览：将修改 {len(planned)} 道（加 --apply 写库）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
