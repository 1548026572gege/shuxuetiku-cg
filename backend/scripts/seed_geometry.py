"""给题目挂结构化几何图形（JSXGraph 数据规范）的演示数据。

选取两道与图形强相关的真题，演示两种交互形态：
1. 1977-江西-09（三角形重心）：A/B/C 可拖动，中线与重心实时联动；
2. 1977-北京卷文-10（二次函数与直线交点）：函数图象、直线与交点标注。

用法：python scripts/seed_geometry.py   （幂等，重复执行覆盖同一规范）
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question  # noqa: E402

SPECS: dict[str, dict] = {
    "1977-江西-09": {
        "boundingbox": [-4, 4, 5, -3],
        "height": 380,
        "elements": [
            {"type": "point", "id": "A", "coords": [-2, -1], "label": "A"},
            {"type": "point", "id": "B", "coords": [3, -1], "label": "B"},
            {"type": "point", "id": "C", "coords": [0.5, 2.5], "label": "C"},
            {"type": "polygon", "id": "triangle", "vertices": ["A", "B", "C"]},
            {"type": "midpoint", "id": "D", "from": "B", "to": "C", "label": "D"},
            {"type": "midpoint", "id": "E", "from": "A", "to": "C", "label": "E"},
            {"type": "midpoint", "id": "F", "from": "A", "to": "B", "label": "F"},
            {"type": "segment", "id": "AD", "from": "A", "to": "D", "dash": True, "color": "#b23c26"},
            {"type": "segment", "id": "BE", "from": "B", "to": "E", "dash": True, "color": "#b23c26"},
            {"type": "segment", "id": "CF", "from": "C", "to": "F", "dash": True, "color": "#b23c26"},
            {"type": "intersection", "id": "G", "of": ["AD", "BE"], "label": "G"},
            {"type": "text", "content": "拖动 A / B / C，三条中线始终交于重心 G", "at": [-3.6, 3.5]},
        ],
    },
    "1977-北京卷文-10": {
        "boundingbox": [-2.5, 6.5, 6.5, -4],
        "axis": True,
        "height": 400,
        "elements": [
            {"type": "function", "id": "f", "fn": "x^2-4*x+3", "color": "#1f4e79"},
            {"type": "point", "id": "L1", "coords": [0, -3], "hidden": True, "fixed": True},
            {"type": "point", "id": "L2", "coords": [4, 1], "hidden": True, "fixed": True},
            {"type": "line", "id": "l", "from": "L1", "to": "L2", "color": "#b23c26", "label": "y=x-3"},
            {"type": "intersection", "id": "P", "of": ["f", "l"], "index": 0, "label": "P"},
            {"type": "intersection", "id": "Q", "of": ["f", "l"], "index": 1, "label": "Q"},
            {"type": "point", "id": "V", "coords": [2, -1], "fixed": True, "label": "V(2,-1)", "color": "#237a3c"},
            {"type": "text", "content": "交点横坐标即方程 x²-4x+3 = x-3 的根", "at": [-2.2, 5.9]},
        ],
    },
}


def main() -> int:
    with SessionLocal() as db:
        for code, spec in SPECS.items():
            question = db.execute(select(Question).where(Question.code == code)).scalars().first()
            if question is None:
                print("未找到题目：", code)
                continue
            question.geometry = spec
            print(f"[挂图] {code} (id={question.id})，元素 {len(spec['elements'])} 个")
        db.commit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
