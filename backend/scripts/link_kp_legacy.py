"""给新导入、尚未挂考点的真题补主考点（可复现 P1 ② 的 293 道归属）。

背景：1952—2020 年真题里有一部分属于新课标已删除的旧大纲内容（算法与程序框图、
极限、定积分、行列式、代数式运算、平面几何证明），按原有考点关键词永远挂不上，
曾长期停留在质量看板「考点未挂」里。本脚本做两件事：

1. 幂等补齐知识树第 13 模块「旧大纲专题」的节点（模块 / 1 章 / 6 考点）；
2. 只处理「没有任何 question_kp 关联」的题目，按「题干 + 选项」规则匹配 + 逐题
   人工表（OVERRIDES）写入 primary_kp_id 与 question_kp。

说明：本轮另外给全库单考点题补过附加考点（向量相似度 0.08 阈值 + 人工复核），
属于检索召回优化，不在本脚本范围内，可复用 `scripts/vector_link_kp.py` 重新计算。

用法：
    python scripts/link_kp_legacy.py            # 只预览，不写库
    python scripts/link_kp_legacy.py --apply    # 写入数据库
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import insert, select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.db.knowledge_tree import KP_TREE  # noqa: E402
from app.models.associations import question_kp  # noqa: E402
from app.models.knowledge import KnowledgePoint  # noqa: E402
from app.models.question import Question  # noqa: E402

LEGACY_MODULE = "旧大纲专题"

# 规则按顺序匹配，只扫题干与选项（解析里的术语容易误判）
RULES: list[tuple[str, str]] = [
    ("算法与程序框图", r"程序框图|算法语句|伪代码|算法流程图|程序运行|执行如图|运行相应|运行如图|秦九韶|执行如下|执行两次|框图中|阅读程序|根据框图|程序，|流程图|工序|工程总时数|十六进制|进位制"),
    ("极限与连续", r"\\lim|极限"),
    ("定积分", r"\\int_|定积分|\\mathrm\{d\}x"),
    ("行列式与线性方程组", r"vmatrix|行列式"),
    ("平面几何与几何证明（旧大纲）", r"正多边形|圆周率|相似的条件|相似三角形|几何证明|内角是多少"),
    ("代数式与方程（旧大纲）", r"分解因式|因式分解|多项式|解方程组|有理数|无理数|正约数|近似值|科学记数法|浓度|酒精|配制|简算|计算："),
    ("命题及其真假判断", r"位同学|老师说|[甲乙丙丁][，、]?.{0,12}说|推理|不全为零"),
    ("排列与组合", r"选法|种数|不同的.{0,6}(方法|排法)|排成一排|节目单|插入|入选|共有.{0,4}种|信封|选修.{0,3}门|组成.{0,4}位数|至少都出现"),
    ("二项式定理", r"二项式|展开式|a_\{0\}|常数项|\\mathrm ?C_\{?\d|\\mathrm ?C_"),
    ("设而不求与韦达定理", r"三根|韦达|两根之和|根与系数"),
    ("指对幂比较大小", r"2\^\{?\\frac|3\^\{?\\frac|\{?\\frac\{4\}\{3\}\}?|比较.{0,4}大小|大小关系|由大到小|之间的大小"),
    ("余弦定理", r"B=120|余弦定理|a\^\{2\}=b\^\{2\}\+c\^\{2\}"),
    ("三角形面积公式", r"S_\{?\\triangle|求 ?S"),
    ("解三角形的实际应用", r"拉线|测量|仰角|俯角|方位角|航行|海里|电柱|坡度"),
    ("正弦定理", r"正弦定理|\\frac\{a\}\{\\sin"),
    ("同角关系与诱导公式", r"\\sin ?(?:300|330|390|585|600|660|750)|\\cos ?(?:300|330|390|585|600|660|750)"),
    ("三角恒等变换", r"\\sin|\\cos|\\tan"),
    ("数量积与夹角", r"向量|\\boldsymbol|\\vec"),
    ("复数的模与方程", r"\\left\| ?[z2]|\\\| ?z|复数的模"),
    ("复数的概念与几何意义", r"虚部|实部|共轭|复平面|纯虚数"),
    ("复数的四则运算", r"\\mathrm\{i\}|复数"),
    ("抽样方法", r"随机数表|抽样|样本容量|分层"),
    ("频率分布直方图", r"直方图|频率分布|条形图|扇形图|百分比|性别比例"),
    ("样本数字特征", r"平均数|中位数|众数|方差|标准差|正点率"),
    ("几何概型", r"几何概型|随机取一点|面积比"),
    ("随机事件与古典概型", r"概率|随机|任取|等可能"),
    ("集合的基本运算", r"参加.{0,6}(项|活动)|至少参加|集合"),
    ("数列的实际应用", r"增长率|复利|分期|贷款|存款"),
    ("等差数列", r"等差数列|公差|天心石|石板"),
    ("数列的概念与表示", r"数列|a_\{?n\}?|各项|通项"),
    ("函数的概念与三要素", r"定义域|值域|反函数|自变量|f\(a\)|f\\left\(a"),
    ("对数与对数函数", r"对数|\\\\log|\\\\lg|\\\\ln"),
    ("指数与指数函数", r"指数|\\^\{?x|\\^\{?\{?x"),
    ("函数解析式的求法", r"解析式"),
    ("函数的最值", r"最值|最大值|最小值"),
    ("函数的单调性", r"单调"),
    ("函数的奇偶性", r"奇函数|偶函数"),
    ("函数零点与零点存在定理", r"零点|解方程|方程.{0,4}的解"),
    ("一元二次不等式的解法", r"解不等式|不等式的解集|2x\^\{2\}\+5x"),
    ("不等式的基本性质", r"a>b|c<b<a|ac<0|若 ?[a-z].{0,12}[<>].{0,6}则|不等号"),
    ("比较大小", r"比较.{0,4}大小|大小关系"),
    ("一元二次方程根的分布", r"有等根|两根|方程.{0,4}根|判别式|Δ"),
    ("函数模型及其应用", r"函数模型|耕地|拖拉机|电价|用电|里程|加油|正点率|匀速|销售|利润|成本|运费|货车|运输"),
    ("空间几何体的结构", r"正多面体|多面体|正方形|矩形|棱柱|棱锥|棱|顶点"),
    ("代数式与方程（旧大纲）", r"解方程|解：|化简|计算"),
]

# 规则命中错位或需要更具体考点的题，逐题人工指定（题号 → 考点名）
OVERRIDES: dict[int, str] = {
    21: "设而不求与韦达定理",
    22: "代数式与方程（旧大纲）",
    39: "代数式与方程（旧大纲）",
    53: "代数式与方程（旧大纲）",
    102: "代数式与方程（旧大纲）",
    139: "代数式与方程（旧大纲）",
    150: "平面几何与几何证明（旧大纲）",
    248: "代数式与方程（旧大纲）",
    468: "代数式与方程（旧大纲）",
    9934: "平面几何与几何证明（旧大纲）",
    10464: "二项式定理",
    14617: "代数式与方程（旧大纲）",
    14640: "代数式与方程（旧大纲）",
    10702: "数列与不等式",
    34: "三角形面积公式",
    129: "正弦定理",
    14846: "余弦定理",
    2556: "数量积与夹角",
    7152: "向量的模与投影",
    9402: "向量的模与投影",
    15200: "向量的模与投影",
    15956: "向量的模与投影",
    2148: "向量的概念与线性运算",
    4248: "频率分布直方图",
    1120: "样本数字特征",
    1141: "样本数字特征",
    13166: "频率分布直方图",
    8084: "集合的基本运算",
    2649: "数列的概念与表示",
    7981: "数列的概念与表示",
    8002: "数列的概念与表示",
    9908: "公式法与分组求和",
    9762: "指数与指数函数",
    4046: "函数的概念与三要素",
    5791: "函数的概念与三要素",
    5813: "函数的概念与三要素",
    8856: "函数零点与零点存在定理",
    8876: "函数零点与零点存在定理",
    11833: "一元二次函数的图象与性质",
    12702: "导数与极值最值",
    7805: "二项式定理",
    2100: "指对幂比较大小",
    2129: "指对幂比较大小",
    1253: "命题及其真假判断",
    16164: "命题及其真假判断",
    247: "命题及其真假判断",
    179: "指数与指数函数",
    190: "指数与指数函数",
    437: "指数与指数函数",
    1021: "指数与指数函数",
    1482: "指数与指数函数",
    1939: "指数与指数函数",
    1965: "指数与指数函数",
    6603: "指数与指数函数",
}


def ensure_legacy_nodes(db) -> int:
    """幂等补齐「旧大纲专题」模块 / 章节 / 考点，返回新增节点数。"""
    codes = {node.code: node for node in db.scalars(select(KnowledgePoint)).all()}
    module_index = next(
        (i for i, module in enumerate(KP_TREE, start=1) if module["name"] == LEGACY_MODULE),
        None,
    )
    if module_index is None:
        raise SystemExit(f"知识树中找不到模块：{LEGACY_MODULE}")

    added = 0
    module = KP_TREE[module_index - 1]
    module_code = f"M{module_index:02d}"
    module_node = codes.get(module_code)
    if module_node is None:
        module_node = KnowledgePoint(
            name=module["name"], code=module_code, level=1, sort_order=module_index
        )
        db.add(module_node)
        db.flush()
        codes[module_code] = module_node
        added += 1

    for chapter_index, chapter in enumerate(module["children"], start=1):
        chapter_code = f"{module_code}-C{chapter_index:02d}"
        chapter_node = codes.get(chapter_code)
        if chapter_node is None:
            chapter_node = KnowledgePoint(
                name=chapter["name"],
                code=chapter_code,
                level=2,
                parent_id=module_node.id,
                sort_order=chapter_index,
                exam_trend=chapter.get("trend"),
            )
            db.add(chapter_node)
            db.flush()
            codes[chapter_code] = chapter_node
            added += 1

        for point_index, point in enumerate(chapter["children"], start=1):
            point_code = f"{chapter_code}-P{point_index:02d}"
            if point_code in codes:
                continue
            point_node = KnowledgePoint(
                name=point["name"],
                code=point_code,
                level=3,
                parent_id=chapter_node.id,
                sort_order=point_index,
                exam_frequency=point.get("frequency"),
                literacy=point.get("literacy"),
                difficulty_range=point.get("difficulty_range"),
                score_range=point.get("score_range"),
            )
            db.add(point_node)
            db.flush()
            codes[point_code] = point_node
            added += 1
            for topic_index, topic_name in enumerate(point.get("children", []), start=1):
                topic_code = f"{point_code}-T{topic_index:02d}"
                if topic_code in codes:
                    continue
                topic_node = KnowledgePoint(
                    name=topic_name,
                    code=topic_code,
                    level=4,
                    parent_id=point_node.id,
                    sort_order=topic_index,
                    exam_frequency=point.get("frequency"),
                    difficulty_range=point.get("difficulty_range"),
                )
                db.add(topic_node)
                db.flush()
                codes[topic_code] = topic_node
                added += 1
    db.commit()
    return added


def guess_kp(question: Question) -> str | None:
    if question.id in OVERRIDES:
        return OVERRIDES[question.id]
    text = question.stem or ""
    if isinstance(question.options, list):
        text += " " + " ".join(str(item) for item in question.options)
    for name, pattern in RULES:
        if re.search(pattern, text):
            return name
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description="给尚未挂考点的真题补主考点")
    parser.add_argument("--apply", action="store_true", help="写入数据库（默认只预览）")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        added_nodes = ensure_legacy_nodes(db)
        print(f"旧大纲专题节点：新增 {added_nodes} 个")

        nodes = {node.name: node for node in db.scalars(select(KnowledgePoint)).all()}
        linked_ids = set(db.scalars(select(question_kp.c.question_id)).all())
        targets = [
            q
            for q in db.scalars(select(Question).order_by(Question.id)).all()
            if q.id not in linked_ids
        ]
        print(f"未挂考点题 {len(targets)} 道")

        assigned: list[tuple[Question, str]] = []
        unmatched: list[Question] = []
        for question in targets:
            name = guess_kp(question)
            if name is None or name not in nodes:
                unmatched.append(question)
                continue
            assigned.append((question, name))

        print("\n归属分布：")
        for name, count in Counter(name for _q, name in assigned).most_common():
            print(f"  {name}: {count}")

        for question, name in assigned:
            stem = (question.stem or "").replace("\n", " ")[:46]
            print(f"  [{question.id}] {stem} => {name}")
        if unmatched:
            print(f"\n未能归属 {len(unmatched)} 道（需人工补充规则或 OVERRIDES）：")
            for question in unmatched:
                print(f"  [{question.id}] {question.code} {(question.stem or '')[:80]}")

        if args.apply and assigned:
            links = []
            for question, name in assigned:
                node = nodes[name]
                question.primary_kp_id = node.id
                links.append({"question_id": question.id, "knowledge_point_id": node.id})
            db.execute(insert(question_kp), links)
            db.commit()
            print(f"\n已写入 {len(links)} 条 question_kp，更新 {len(assigned)} 道主考点")
        elif not args.apply:
            print("\n预览模式：未写库，确认后加 --apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
