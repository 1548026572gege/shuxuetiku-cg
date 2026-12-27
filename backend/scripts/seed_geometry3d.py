"""给题目挂三维几何图形（Three.js 数据规范）的试点数据。

按题号挑了三道立体几何题，覆盖点、线段、多边形、球、圆锥、角度标注、可拖动顶点、
向量箭头与二面角标注：
1. 1982-全国卷文-06（正方体 ABCD-A₁B₁C₁D₁ 与异面直线 A₁B、B₁C 所成角）：
   8 个可拖动顶点、12 条引用顶点 id 的棱，两条异面直线用带标签的高亮向量；
2. 2019-全国I卷理-12（三棱锥 P-ABC 的四个顶点都在球 O 上）：
   4 个可拖动顶点、6 条引用顶点 id 的棱，半透明外接球的球心引用不可拖动的点 O；
3. 1952-全国卷-11（直圆锥底面半径 3、斜高 5，即高 4）：
   底面圆用 24 边形近似、一条高亮母线与虚线轴，半透明锥体，标注半顶角，
   另加一个演示性的二面角标注（平面过顶点与一条直径，与底面沿直径成 90°）。

用法：python scripts/seed_geometry3d.py   （幂等，重复执行覆盖同题数据）
规范见 docs/部署文档 8.10。
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question  # noqa: E402

PRIMARY = "#1f4e79"
ACCENT = "#b23c26"


def circle_points(radius: float, height: float, segments: int = 24) -> list[list[float]]:
    """在 y = height 的水平面上取圆上等分点，用于多边形近似圆。"""
    return [
        [
            round(radius * math.cos(2 * math.pi * index / segments), 4),
            height,
            round(radius * math.sin(2 * math.pi * index / segments), 4),
        ]
        for index in range(segments)
    ]


def cube_spec() -> dict:
    """棱长 2、中心在原点的正方体；y 轴竖直向上，8 个顶点均可拖动。"""
    vertices = {
        "A": [-1, -1, -1],
        "B": [1, -1, -1],
        "C": [1, -1, 1],
        "D": [-1, -1, 1],
        "A1": [-1, 1, -1],
        "B1": [1, 1, -1],
        "C1": [1, 1, 1],
        "D1": [-1, 1, 1],
    }
    edges = [
        ("AB", "A", "B"),
        ("BC", "B", "C"),
        ("CD", "C", "D"),
        ("DA", "D", "A"),
        ("A1B1", "A1", "B1"),
        ("B1C1", "B1", "C1"),
        ("C1D1", "C1", "D1"),
        ("D1A1", "D1", "A1"),
        ("AA1", "A", "A1"),
        ("BB1", "B", "B1"),
        ("CC1", "C", "C1"),
        ("DD1", "D", "D1"),
    ]
    elements: list[dict] = [
        {
            "type": "point",
            "id": name,
            "pos": pos,
            "label": name.replace("1", "₁"),
            "draggable": True,
        }
        for name, pos in vertices.items()
    ]
    # 棱直接写顶点 id，拖动顶点时棱线跟着变形
    elements += [
        {"type": "segment", "id": f"edge-{edge}", "from": start, "to": end}
        for edge, start, end in edges
    ]
    # 异面直线 A₁B 与 B₁C：问的正是这两条直线所成的角（60°），用带箭头的向量表示
    elements += [
        {"type": "vector", "id": "skew-A1B", "from": "A1", "to": "B", "label": "A₁B", "color": ACCENT},
        {"type": "vector", "id": "skew-B1C", "from": "B1", "to": "C", "label": "B₁C", "color": ACCENT},
    ]
    return {"boundingbox": {"x": 2, "y": 2, "z": 2}, "height": 420, "elements": elements}


def tetra_sphere_spec() -> dict:
    """正三棱锥 P-ABC（底面边长 2、PA=PB=PC）及其外接球。"""
    base_radius = 2 / math.sqrt(3)
    # 底面正三角形放在 y = 0 平面：一个顶点指向 -z，另两个在 +z 一侧
    a = [0.0, 0.0, round(-base_radius, 4)]
    b = [round(base_radius * math.cos(math.pi / 6), 4), 0.0, round(base_radius * math.sin(math.pi / 6), 4)]
    c = [round(-base_radius * math.cos(math.pi / 6), 4), 0.0, round(base_radius * math.sin(math.pi / 6), 4)]
    height = 2.6
    p = [0.0, height, 0.0]
    # 顶点在底面的投影即底面外心，外接球心在轴上：y0 = (h² - R²) / (2h)
    center_y = round((height**2 - base_radius**2) / (2 * height), 4)
    radius = round(height - center_y, 4)
    elements: list[dict] = [
        {"type": "point", "id": "P", "pos": p, "label": "P", "draggable": True},
        {"type": "point", "id": "A", "pos": a, "label": "A", "draggable": True},
        {"type": "point", "id": "B", "pos": b, "label": "B", "draggable": True},
        {"type": "point", "id": "C", "pos": c, "label": "C", "draggable": True},
        # 球心 O 只提供坐标给 sphere.center 引用，本身不可拖动
        {"type": "point", "id": "O", "pos": [0.0, center_y, 0.0], "label": "O", "draggable": False},
        {
            "type": "sphere",
            "id": "circumsphere",
            "center": "O",
            "radius": radius,
            "opacity": 0.12,
            "wireframe": True,
        },
    ]
    # 六条棱引用顶点 id，拖动顶点时棱线联动
    for start, end in (("P", "A"), ("P", "B"), ("P", "C"), ("A", "B"), ("B", "C"), ("C", "A")):
        elements.append(
            {
                "type": "segment",
                "id": f"edge-{start}{end}",
                "from": start,
                "to": end,
            }
        )
    return {"boundingbox": {"x": 3, "y": 3, "z": 3}, "height": 420, "elements": elements}


def cone_spec() -> dict:
    """直圆锥：底面半径 3、斜高 5，故高 4；底面圆用 24 边形近似。"""
    base_radius = 3.0
    height = 4.0
    elements: list[dict] = [
        {"type": "polygon", "id": "base-circle", "points": circle_points(base_radius, 0.0), "opacity": 0.1},
        {"type": "cone", "id": "cone-body", "center": [0.0, 0.0, 0.0], "radius": base_radius, "height": height},
        {"type": "point", "id": "V", "pos": [0.0, height, 0.0], "label": "P"},
        {"type": "point", "id": "M", "pos": [base_radius, 0.0, 0.0], "label": "M"},
        {"type": "point", "id": "A", "pos": [-base_radius, 0.0, 0.0], "label": "A"},
        # 底面上的辅助点 D，只用于确定二面角的第二个面（底面）
        {"type": "point", "id": "D", "pos": [0.0, 0.0, -base_radius]},
        {"type": "label", "pos": [0.0, 0.0, 0.6], "text": "O"},
        {"type": "segment", "id": "generatrix", "from": "M", "to": "V", "color": ACCENT},
        {"type": "segment", "id": "axis", "from": [0.0, 0.0, 0.0], "to": "V", "dashed": True, "color": ACCENT},
        # 半顶角 ∠OPM：轴与母线的夹角（arctan(3/4) ≈ 36.87°）
        {"type": "angle", "id": "apex-angle", "points": [[0.0, 0.0, 0.0], [0.0, height, 0.0], [base_radius, 0.0, 0.0]]},
        # 演示性二面角：平面 VMA 与底面沿直径 MA 所成的角（90°），并非半顶角
        {"type": "dihedral", "id": "base-dihedral", "points": ["V", "M", "A", "D"]},
    ]
    return {"boundingbox": {"x": 6, "y": 4, "z": 6}, "axis": True, "height": 420, "elements": elements}


SPECS: dict[str, dict] = {
    "1982-全国卷文-06": cube_spec(),
    "2019-全国I卷理-12": tetra_sphere_spec(),
    "1952-全国卷-11": cone_spec(),
}


def main() -> int:
    with SessionLocal() as db:
        for code, spec in SPECS.items():
            question = db.execute(select(Question).where(Question.code == code)).scalars().first()
            if question is None:
                print("未找到题目，跳过：", code)
                continue
            question.geometry3d = spec
            print(f"[三维] {code} (id={question.id})，元素 {len(spec['elements'])} 个")
        db.commit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
