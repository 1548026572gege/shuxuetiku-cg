"""知识体系与示例题目种子数据（框架演示用，正式内容需按审核流程录入）。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.knowledge import KnowledgePoint
from app.models.learning import Favorite, StudyPlan, User, UserAnswer, WrongQuestion
from app.models.paper import Paper, PaperItem
from app.models.question import Question, QuestionRelation, Tag

KP_TREE: list[dict] = [
    {
        "name": "集合与常用逻辑用语",
        "children": [
            {
                "name": "集合",
                "trend": "集合运算为每年必考的选择题，多以不等式解集、离散数集交集形式出现。",
                "children": [
                    {
                        "name": "集合的概念与运算",
                        "frequency": "高频",
                        "literacy": "数学抽象、数学运算",
                        "difficulty_range": "基础",
                        "score_range": "5 分（选择/填空）",
                        "children": ["集合的交并补运算"],
                    }
                ],
            }
        ],
    },
    {
        "name": "一元二次函数、方程和不等式",
        "children": [
            {
                "name": "基本不等式",
                "trend": "基本不等式常与函数最值、实际应用结合考查。",
                "children": [
                    {
                        "name": "利用基本不等式求最值",
                        "frequency": "高频",
                        "literacy": "数学运算、逻辑推理",
                        "difficulty_range": "中档",
                        "score_range": "5—12 分",
                        "children": ["对勾函数最值"],
                    }
                ],
            }
        ],
    },
    {
        "name": "函数概念与性质",
        "children": [
            {
                "name": "函数的概念与性质",
                "trend": "函数性质常以抽象函数、奇偶性、单调性综合形式出现。",
                "children": [
                    {
                        "name": "函数的单调性与最值",
                        "frequency": "高频",
                        "literacy": "数学抽象、逻辑推理",
                        "difficulty_range": "中档—较难",
                        "score_range": "5—17 分",
                        "children": ["利用单调性求最值", "抽象函数单调性与奇偶性"],
                    }
                ],
            }
        ],
    },
    {
        "name": "复数",
        "children": [
            {
                "name": "复数的概念与运算",
                "trend": "复数每年固定 1 题，以四则运算、模和共轭为核心。",
                "children": [
                    {
                        "name": "复数的四则运算",
                        "frequency": "高频",
                        "literacy": "数学运算",
                        "difficulty_range": "基础",
                        "score_range": "5 分",
                        "children": ["复数代数形式运算"],
                    },
                    {
                        "name": "复数的模与几何意义",
                        "frequency": "高频",
                        "literacy": "直观想象、数学运算",
                        "difficulty_range": "基础",
                        "score_range": "5 分",
                        "children": ["求复数的模"],
                    },
                ],
            }
        ],
    },
    {
        "name": "三角函数与解三角形",
        "children": [
            {
                "name": "解三角形",
                "trend": "正余弦定理与面积、最值结合，既是小题也是解答题常客。",
                "children": [
                    {
                        "name": "正余弦定理的应用",
                        "frequency": "高频",
                        "literacy": "数学运算、逻辑推理",
                        "difficulty_range": "中档",
                        "score_range": "5—12 分",
                        "children": ["边角互化求边"],
                    }
                ],
            }
        ],
    },
    {
        "name": "数列",
        "children": [
            {
                "name": "等差数列与等比数列",
                "trend": "基本量运算稳定考查，求和与递推构造是提分重点。",
                "children": [
                    {
                        "name": "等差数列基本量运算",
                        "frequency": "高频",
                        "literacy": "数学运算、逻辑推理",
                        "difficulty_range": "基础—中档",
                        "score_range": "5—12 分",
                        "children": ["求通项与求和"],
                    },
                    {
                        "name": "数列求和",
                        "frequency": "高频",
                        "literacy": "数学运算、逻辑推理",
                        "difficulty_range": "中档—较难",
                        "score_range": "10—12 分",
                        "children": ["裂项相消求和"],
                    },
                ],
            }
        ],
    },
    {
        "name": "立体几何",
        "children": [
            {
                "name": "空间位置关系",
                "trend": "空间角与位置关系证明是立体几何必考内容。",
                "children": [
                    {
                        "name": "空间角",
                        "frequency": "高频",
                        "literacy": "直观想象、逻辑推理",
                        "difficulty_range": "中档",
                        "score_range": "5—12 分",
                        "children": ["异面直线所成角"],
                    }
                ],
            }
        ],
    },
    {
        "name": "平面解析几何",
        "children": [
            {
                "name": "圆锥曲线",
                "trend": "直线与圆锥曲线位置关系为压轴常客，弦长、定点定值是核心。",
                "children": [
                    {
                        "name": "直线与椭圆的位置关系",
                        "frequency": "高频",
                        "literacy": "直观想象、数学运算",
                        "difficulty_range": "较难—压轴",
                        "score_range": "12—17 分",
                        "children": ["弦长问题"],
                    }
                ],
            }
        ],
    },
    {
        "name": "计数原理、概率与统计",
        "children": [
            {
                "name": "古典概型",
                "trend": "古典概型与计数原理结合，是概率解答题的基础。",
                "children": [
                    {
                        "name": "古典概型计算",
                        "frequency": "中频",
                        "literacy": "数学建模、数据分析",
                        "difficulty_range": "基础—中档",
                        "score_range": "5—12 分",
                        "children": ["基本事件计数"],
                    }
                ],
            }
        ],
    },
    {
        "name": "导数及其应用",
        "children": [
            {
                "name": "导数与函数性质",
                "trend": "极值最值、恒成立与不等式证明是导数压轴的主线。",
                "children": [
                    {
                        "name": "利用导数求极值",
                        "frequency": "高频",
                        "literacy": "数学抽象、数学运算",
                        "difficulty_range": "中档—较难",
                        "score_range": "10—17 分",
                        "children": ["三次函数极值"],
                    }
                ],
            }
        ],
    },
]

QUESTIONS: list[dict] = [
    {
        "code": "2022-新高考Ⅰ卷-01",
        "origin": "真题",
        "stem": "若集合 $M=\\{x\\mid \\sqrt{x}<4\\}$，$N=\\{x\\mid 3x\\ge 1\\}$，则 $M\\cap N=$（　　）",
        "options": [
            {"key": "A", "text": "$\\{x\\mid 0\\le x<2\\}$"},
            {"key": "B", "text": "$\\{x\\mid \\frac{1}{3}\\le x<2\\}$"},
            {"key": "C", "text": "$\\{x\\mid 3\\le x<16\\}$"},
            {"key": "D", "text": "$\\{x\\mid \\frac{1}{3}\\le x<16\\}$"},
        ],
        "answer": "D",
        "analysis": "由 $\\sqrt{x}<4$ 且 $x\\ge 0$ 解得 $0\\le x<16$；由 $3x\\ge 1$ 解得 $x\\ge\\frac{1}{3}$。两集合取交集得 $\\frac{1}{3}\\le x<16$。",
        "tips": "集合运算先单独解不等式，再画数轴取交集，注意根号下非负这一隐含条件。",
        "pitfalls": "忽略 $x\\ge 0$，误把 $M$ 写成 $x<16$。",
        "question_type": 1,
        "difficulty": 1,
        "year": 2022,
        "paper": "新高考Ⅰ卷",
        "region": "全国",
        "source": "2022 年普通高等学校招生全国统一考试（新高考Ⅰ卷）第 1 题",
        "stage": "一轮",
        "score": 5,
        "duration": 90,
        "kp": "集合的交并补运算",
        "tags": ["集合运算", "高频考点"],
    },
    {
        "code": "2023-新课标Ⅰ卷-01",
        "origin": "真题",
        "stem": "已知集合 $M=\\{-2,-1,0,1,2\\}$，$N=\\{x\\mid x^{2}-x-6\\ge 0\\}$，则 $M\\cap N=$（　　）",
        "options": [
            {"key": "A", "text": "$\\{-2,-1,0,1\\}$"},
            {"key": "B", "text": "$\\{0,1,2\\}$"},
            {"key": "C", "text": "$\\{-2\\}$"},
            {"key": "D", "text": "$\\{2\\}$"},
        ],
        "answer": "C",
        "analysis": "由 $x^{2}-x-6=(x-3)(x+2)\\ge 0$ 得 $x\\le -2$ 或 $x\\ge 3$，即 $N=(-\\infty,-2]\\cup[3,+\\infty)$。将 $M$ 中元素逐一检验，只有 $-2$ 属于 $N$，故 $M\\cap N=\\{-2\\}$。",
        "tips": "有限集与无限集求交集时，直接逐元素验证最快。",
        "pitfalls": "解一元二次不等式时符号方向弄反，误选 $\\{2\\}$。",
        "question_type": 1,
        "difficulty": 1,
        "year": 2023,
        "paper": "新课标Ⅰ卷",
        "region": "全国",
        "source": "2023 年普通高等学校招生全国统一考试（新课标Ⅰ卷）第 1 题",
        "stage": "一轮",
        "score": 5,
        "duration": 90,
        "kp": "集合的交并补运算",
        "tags": ["集合运算", "高频考点"],
    },
    {
        "code": "2021-新高考Ⅰ卷-01",
        "origin": "真题",
        "stem": "设集合 $A=\\{x\\mid -2<x<4\\}$，$B=\\{2,3,4,5\\}$，则 $A\\cap B=$（　　）",
        "options": [
            {"key": "A", "text": "$\\{2\\}$"},
            {"key": "B", "text": "$\\{2,3\\}$"},
            {"key": "C", "text": "$\\{3,4\\}$"},
            {"key": "D", "text": "$\\{2,3,4\\}$"},
        ],
        "answer": "B",
        "analysis": "检验 $B$ 中各元素：$2\\in(-2,4)$，$3\\in(-2,4)$，$4\\notin(-2,4)$，$5\\notin(-2,4)$，所以 $A\\cap B=\\{2,3\\}$。",
        "tips": "端点开闭是集合题的常见陷阱，$4$ 不在开区间内。",
        "question_type": 1,
        "difficulty": 1,
        "year": 2021,
        "paper": "新高考Ⅰ卷",
        "region": "全国",
        "source": "2021 年普通高等学校招生全国统一考试（新高考Ⅰ卷）第 1 题",
        "stage": "同步",
        "score": 5,
        "duration": 60,
        "kp": "集合的交并补运算",
        "tags": ["集合运算", "基础题"],
    },
    {
        "code": "2019-全国Ⅰ卷-理-01",
        "origin": "真题",
        "stem": "已知集合 $M=\\{x\\mid -4<x<2\\}$，$N=\\{x\\mid x^{2}-x-6<0\\}$，则 $M\\cap N=$（　　）",
        "options": [
            {"key": "A", "text": "$\\{x\\mid -4<x<3\\}$"},
            {"key": "B", "text": "$\\{x\\mid -4<x<-2\\}$"},
            {"key": "C", "text": "$\\{x\\mid -2<x<2\\}$"},
            {"key": "D", "text": "$\\{x\\mid 2<x<3\\}$"},
        ],
        "answer": "C",
        "analysis": "由 $x^{2}-x-6<0$ 得 $(x-3)(x+2)<0$，即 $-2<x<3$。与 $-4<x<2$ 取交集得 $-2<x<2$。",
        "tips": "两个区间求交集，取左端点较大者、右端点较小者。",
        "question_type": 1,
        "difficulty": 1,
        "year": 2019,
        "paper": "全国Ⅰ卷",
        "region": "全国",
        "source": "2019 年普通高等学校招生全国统一考试（全国Ⅰ卷·理）第 1 题",
        "stage": "一轮",
        "score": 5,
        "duration": 90,
        "kp": "集合的交并补运算",
        "tags": ["集合运算", "基础题"],
    },
    {
        "code": "2020-全国Ⅰ卷-理-01",
        "origin": "真题",
        "stem": "若 $z=1+i$，则 $|z^{2}-2z|=$（　　）",
        "options": [
            {"key": "A", "text": "$0$"},
            {"key": "B", "text": "$1$"},
            {"key": "C", "text": "$\\sqrt{2}$"},
            {"key": "D", "text": "$2$"},
        ],
        "answer": "D",
        "analysis": "$z^{2}=(1+i)^{2}=2i$，$2z=2+2i$，故 $z^{2}-2z=2i-(2+2i)=-2$，$|-2|=2$。",
        "tips": "复数题先算括号内整体，再取模，避免展开后遗漏 $i^{2}=-1$。",
        "pitfalls": "把 $(1+i)^{2}$ 误算为 $1+i^{2}=0$。",
        "question_type": 1,
        "difficulty": 1,
        "year": 2020,
        "paper": "全国Ⅰ卷",
        "region": "全国",
        "source": "2020 年普通高等学校招生全国统一考试（全国Ⅰ卷·理）第 1 题",
        "stage": "一轮",
        "score": 5,
        "duration": 90,
        "kp": "求复数的模",
        "tags": ["复数", "基础题"],
    },
    {
        "code": "2022-新高考Ⅰ卷-02",
        "origin": "真题",
        "stem": "若 $i(1-z)=1$，则 $z+\\bar{z}=$（　　）",
        "options": [
            {"key": "A", "text": "$-2$"},
            {"key": "B", "text": "$-1$"},
            {"key": "C", "text": "$1$"},
            {"key": "D", "text": "$2$"},
        ],
        "answer": "D",
        "analysis": "由 $i(1-z)=1$ 得 $1-z=\\frac{1}{i}=-i$，故 $z=1+i$，$\\bar{z}=1-i$，$z+\\bar{z}=2$。",
        "tips": "$\\frac{1}{i}=-i$ 是常用结论；也可先设 $z=a+bi$ 代入求解。",
        "question_type": 1,
        "difficulty": 1,
        "year": 2022,
        "paper": "新高考Ⅰ卷",
        "region": "全国",
        "source": "2022 年普通高等学校招生全国统一考试（新高考Ⅰ卷）第 2 题",
        "stage": "一轮",
        "score": 5,
        "duration": 90,
        "kp": "复数代数形式运算",
        "tags": ["复数", "高频考点"],
    },
    {
        "code": "2023-新课标Ⅰ卷-02",
        "origin": "真题",
        "stem": "已知 $z=\\dfrac{1-i}{2+2i}$，则 $z-\\bar{z}=$（　　）",
        "options": [
            {"key": "A", "text": "$-i$"},
            {"key": "B", "text": "$i$"},
            {"key": "C", "text": "$0$"},
            {"key": "D", "text": "$1$"},
        ],
        "answer": "A",
        "analysis": "$z=\\dfrac{1-i}{2(1+i)}=\\dfrac{(1-i)^{2}}{2(1+i)(1-i)}=\\dfrac{-2i}{2\\times 2}=-\\dfrac{i}{2}$，故 $\\bar{z}=\\dfrac{i}{2}$，$z-\\bar{z}=-i$。",
        "tips": "分母为 $a+bi$ 时同乘共轭复数，能快速化简为纯虚数或实数。",
        "pitfalls": "忘记分子分母同乘 $1-i$，导致符号错误。",
        "question_type": 1,
        "difficulty": 1,
        "year": 2023,
        "paper": "新课标Ⅰ卷",
        "region": "全国",
        "source": "2023 年普通高等学校招生全国统一考试（新课标Ⅰ卷）第 2 题",
        "stage": "一轮",
        "score": 5,
        "duration": 100,
        "kp": "复数代数形式运算",
        "tags": ["复数", "高频考点"],
    },
    {
        "code": "2021-新高考Ⅰ卷-13",
        "origin": "真题",
        "stem": "已知函数 $f(x)=x^{3}\\left(a\\cdot 2^{x}-2^{-x}\\right)$ 是偶函数，则 $a=$ ______。",
        "answer": "1",
        "analysis": "$f$ 为偶函数，则对任意 $x$ 有 $f(-x)=f(x)$，即 $-x^{3}\\left(a\\cdot 2^{-x}-2^{x}\\right)=x^{3}\\left(a\\cdot 2^{x}-2^{-x}\\right)$。对 $x\\ne 0$ 整理得 $(1-a)\\left(2^{x}+2^{-x}\\right)=0$，而 $2^{x}+2^{-x}>0$，故 $a=1$。",
        "board_content": "① 写出 $-x$ 时的函数值；② 利用偶函数定义列恒等式；③ 合并同类项得 $(1-a)(2^{x}+2^{-x})=0$；④ 判定 $2^{x}+2^{-x}>0$，得 $a=1$。",
        "tips": "含参数的奇偶性问题，本质是恒等式对任意 $x$ 成立，可令特殊值快速验证（如 $x=1$）。",
        "pitfalls": "只在特殊值处验证而不说明恒等性，或忽略 $2^{x}+2^{-x}>0$ 的说明。",
        "question_type": 3,
        "difficulty": 2,
        "year": 2021,
        "paper": "新高考Ⅰ卷",
        "region": "全国",
        "source": "2021 年普通高等学校招生全国统一考试（新高考Ⅰ卷）第 13 题",
        "stage": "一轮",
        "score": 5,
        "duration": 150,
        "kp": "抽象函数单调性与奇偶性",
        "tags": ["函数性质", "奇偶性", "高频考点"],
    },
    {
        "code": "母题-函数-01",
        "origin": "母题",
        "stem": "已知 $x>0$，求函数 $f(x)=x+\\dfrac{4}{x}$ 的最小值，并指出取得最小值时 $x$ 的值。",
        "answer": "当 $x=2$ 时，$f(x)$ 取得最小值 $4$。",
        "analysis": "由于 $x>0$，由基本不等式得 $x+\\dfrac{4}{x}\\ge 2\\sqrt{x\\cdot\\dfrac{4}{x}}=4$，当且仅当 $x=\\dfrac{4}{x}$，即 $x=2$ 时取等号，故最小值为 $4$。",
        "board_content": "审题：正数条件下的“和式”最值 → 识别结构 $x+\\frac{a}{x}$ → 套用基本不等式 → 验证取等条件 → 结论。",
        "tips": "适用条件：$x>0$、$a>0$；操作步骤：配成 $x+\\frac{a}{x}$ 后用基本不等式；本题示范取等条件 $x=\\sqrt{a}$。",
        "summary": "对勾函数 $f(x)=x+\\dfrac{a}{x}\\,(a>0)$ 在 $(0,\\sqrt{a}]$ 上单调递减，在 $[\\sqrt{a},+\\infty)$ 上单调递增，最小值 $2\\sqrt{a}$。",
        "pitfalls": "不验证取等条件；忽略 $x>0$ 直接使用基本不等式。",
        "question_type": 4,
        "difficulty": 2,
        "source": "母题模型：对勾函数最值",
        "stage": "一轮",
        "score": 10,
        "duration": 300,
        "kp": "对勾函数最值",
        "tags": ["母题模型", "基本不等式"],
    },
    {
        "code": "变式-函数-01",
        "origin": "变式",
        "stem": "已知 $x>0$，求函数 $f(x)=x+\\dfrac{9}{x}$ 的最小值。",
        "answer": "最小值为 $6$，此时 $x=3$。",
        "analysis": "由基本不等式 $x+\\dfrac{9}{x}\\ge 2\\sqrt{9}=6$，当且仅当 $x=\\dfrac{9}{x}$，即 $x=3$ 时取等号。",
        "tips": "与母题相比仅改变常数，方法完全一致：识别 $x+\\frac{a}{x}$ 结构，最小值 $2\\sqrt{a}$。",
        "question_type": 4,
        "difficulty": 2,
        "source": "母题变式：改变常数",
        "stage": "一轮",
        "score": 10,
        "duration": 240,
        "kp": "对勾函数最值",
        "tags": ["变式", "基本不等式"],
    },
    {
        "code": "变式-函数-02",
        "origin": "变式",
        "stem": "已知 $x>0$，$a>0$，求函数 $f(x)=x+\\dfrac{a}{x}$ 的最小值（用 $a$ 表示）。",
        "answer": "最小值为 $2\\sqrt{a}$，此时 $x=\\sqrt{a}$。",
        "analysis": "由基本不等式 $x+\\dfrac{a}{x}\\ge 2\\sqrt{x\\cdot\\dfrac{a}{x}}=2\\sqrt{a}$，当且仅当 $x=\\dfrac{a}{x}$，即 $x=\\sqrt{a}$ 时取等号。",
        "tips": "参数化变式：把常数升级为参数，结论形式不变，体现“做一题、通一类”。",
        "question_type": 4,
        "difficulty": 2,
        "source": "母题变式：引入参数",
        "stage": "二轮",
        "score": 10,
        "duration": 300,
        "kp": "对勾函数最值",
        "tags": ["变式", "基本不等式", "一题多解"],
    },
    {
        "code": "母题-数列-01",
        "origin": "母题",
        "stem": "已知等差数列 $\\{a_{n}\\}$ 中 $a_{1}=1$，公差 $d=2$，求通项公式 $a_{n}$ 与前 $n$ 项和 $S_{n}$。",
        "answer": "$a_{n}=2n-1$，$S_{n}=n^{2}$。",
        "analysis": "由 $a_{n}=a_{1}+(n-1)d=1+2(n-1)=2n-1$；又 $S_{n}=\\dfrac{n(a_{1}+a_{n})}{2}=\\dfrac{n(1+2n-1)}{2}=n^{2}$。",
        "board_content": "① 写出通项公式结构；② 代入 $a_{1},d$ 得 $a_{n}$；③ 选用求和公式 $S_{n}=\\frac{n(a_{1}+a_{n})}{2}$；④ 化简得 $n^{2}$。",
        "tips": "等差数列“知三求二”：$a_{1},d,n,a_{n},S_{n}$ 中已知三个即可求其余。",
        "summary": "等差基本量问题统一化为 $a_{1}$ 与 $d$ 的方程求解。",
        "pitfalls": "把 $a_{n}=a_{1}+(n-1)d$ 误写成 $a_{1}+nd$。",
        "question_type": 4,
        "difficulty": 1,
        "source": "母题模型：等差数列基本量",
        "stage": "同步",
        "score": 10,
        "duration": 300,
        "kp": "求通项与求和",
        "tags": ["母题模型", "数列"],
    },
    {
        "code": "母题-数列-02",
        "origin": "母题",
        "stem": "求数列 $\\left\\{\\dfrac{1}{(2n-1)(2n+1)}\\right\\}$ 的前 $n$ 项和 $S_{n}$。",
        "answer": "$S_{n}=\\dfrac{n}{2n+1}$。",
        "analysis": "由 $\\dfrac{1}{(2n-1)(2n+1)}=\\dfrac{1}{2}\\left(\\dfrac{1}{2n-1}-\\dfrac{1}{2n+1}\\right)$，累加后中间项两两相消，得 $S_{n}=\\dfrac{1}{2}\\left(1-\\dfrac{1}{2n+1}\\right)=\\dfrac{n}{2n+1}$。",
        "board_content": "① 观察分母为两个相邻奇数之积；② 裂项：$\\frac{1}{AB}=\\frac{1}{B-A}\\left(\\frac{1}{A}-\\frac{1}{B}\\right)$；③ 写出前 $n$ 项并相消；④ 化简并检验 $n=1$。",
        "tips": "裂项相消的识别信号：分母为两个因子之积、因子成等差。",
        "summary": "裂项相消三步：裂项 → 写出前几项观察相消规律 → 化简并用 $n=1$ 检验。",
        "pitfalls": "漏乘系数 $\\frac{1}{2}$；相消后剩余项的符号写错。",
        "question_type": 4,
        "difficulty": 2,
        "source": "母题模型：裂项相消求和",
        "stage": "一轮",
        "score": 12,
        "duration": 420,
        "kp": "裂项相消求和",
        "tags": ["母题模型", "数列求和"],
    },
    {
        "code": "变式-数列-01",
        "origin": "变式",
        "stem": "求数列 $\\left\\{\\dfrac{1}{n(n+1)}\\right\\}$ 的前 $n$ 项和 $S_{n}$。",
        "answer": "$S_{n}=\\dfrac{n}{n+1}$。",
        "analysis": "由 $\\dfrac{1}{n(n+1)}=\\dfrac{1}{n}-\\dfrac{1}{n+1}$，累加相消得 $S_{n}=1-\\dfrac{1}{n+1}=\\dfrac{n}{n+1}$。",
        "tips": "分母因子差为 $1$ 时无需额外系数，与母题对比体会系数来源。",
        "question_type": 4,
        "difficulty": 2,
        "source": "母题变式：改变分母结构",
        "stage": "一轮",
        "score": 10,
        "duration": 300,
        "kp": "裂项相消求和",
        "tags": ["变式", "数列求和"],
    },
    {
        "code": "母题-导数-01",
        "origin": "母题",
        "stem": "求函数 $f(x)=x^{3}-3x$ 的极值。",
        "answer": "极大值为 $f(-1)=2$，极小值为 $f(1)=-2$。",
        "analysis": "$f'(x)=3x^{2}-3=3(x-1)(x+1)$，令 $f'(x)=0$ 得 $x=-1$ 或 $x=1$。当 $x<-1$ 时 $f'(x)>0$，当 $-1<x<1$ 时 $f'(x)<0$，当 $x>1$ 时 $f'(x)>0$，故 $f(x)$ 在 $x=-1$ 处取极大值 $2$，在 $x=1$ 处取极小值 $-2$。",
        "board_content": "① 求导并因式分解；② 求驻点；③ 列表判断导数符号；④ 由“先增后减为极大、先减后增为极小”得结论。",
        "tips": "三次函数极值题固定流程：求导 → 求根 → 判号 → 定极值。",
        "summary": "极值判定看导数符号变化，不能只看 $f'(x)=0$。",
        "pitfalls": "不列表判号，直接把驻点当作极值点。",
        "question_type": 4,
        "difficulty": 2,
        "source": "母题模型：三次函数极值",
        "stage": "一轮",
        "score": 12,
        "duration": 420,
        "kp": "三次函数极值",
        "tags": ["母题模型", "导数"],
    },
    {
        "code": "母题-立体几何-01",
        "origin": "母题",
        "stem": "在正方体 $ABCD-A_{1}B_{1}C_{1}D_{1}$ 中，求异面直线 $A_{1}B$ 与 $B_{1}C$ 所成角的大小。",
        "answer": "$60^\\circ$。",
        "analysis": "由 $B_{1}C\\parallel A_{1}D$，得 $\\angle BA_{1}D$ 即为所求角。又 $A_{1}B$、$BD$、$A_{1}D$ 均为正方体的面对角线，故 $\\triangle A_{1}BD$ 为正三角形，$\\angle BA_{1}D=60^\\circ$。",
        "board_content": "① 找平行线平移：$B_{1}C\\parallel A_{1}D$；② 作出角 $\\angle BA_{1}D$；③ 判断三角形形状；④ 得出角的大小。",
        "tips": "异面直线所成角常用“平移法”：在图中寻找与其中一条直线平行的线，把角转化到同一三角形中计算。",
        "summary": "异面直线所成角范围 $(0^\\circ,90^\\circ]$，平移后常用等腰或正三角形求解。",
        "pitfalls": "平移后未说明所成角为锐角或直角，直接取三角形内角。",
        "question_type": 4,
        "difficulty": 2,
        "source": "母题模型：异面直线所成角",
        "stage": "一轮",
        "score": 12,
        "duration": 420,
        "kp": "异面直线所成角",
        "tags": ["母题模型", "立体几何", "平移法"],
    },
    {
        "code": "母题-解三角形-01",
        "origin": "母题",
        "stem": "在 $\\triangle ABC$ 中，$a=2$，$A=30^\\circ$，$B=45^\\circ$，求边 $b$。",
        "answer": "$b=2\\sqrt{2}$。",
        "analysis": "由正弦定理 $\\dfrac{a}{\\sin A}=\\dfrac{b}{\\sin B}$ 得 $b=\\dfrac{a\\sin B}{\\sin A}=\\dfrac{2\\times\\frac{\\sqrt{2}}{2}}{\\frac{1}{2}}=2\\sqrt{2}$。",
        "board_content": "① 判断已知两角一边，选正弦定理；② 写出比例式；③ 代入求值；④ 检查边角对应关系。",
        "tips": "“两角一边”用正弦定理，“两边夹角”用余弦定理。",
        "pitfalls": "正弦定理中边与角的对应关系错位，导致代入错误。",
        "question_type": 4,
        "difficulty": 1,
        "source": "母题模型：正弦定理求边",
        "stage": "同步",
        "score": 10,
        "duration": 240,
        "kp": "边角互化求边",
        "tags": ["母题模型", "解三角形"],
    },
    {
        "code": "母题-概率-01",
        "origin": "母题",
        "stem": "同时抛掷两枚质地均匀的硬币，求“恰好一枚正面朝上”的概率。",
        "answer": "$\\dfrac{1}{2}$。",
        "analysis": "样本空间为 $\\{正正,正反,反正,反反\\}$，共 $4$ 个等可能基本事件；“恰好一枚正面朝上”包含 $\\{正反,反正\\}$ 共 $2$ 个基本事件，故所求概率 $P=\\dfrac{2}{4}=\\dfrac{1}{2}$。",
        "board_content": "① 明确试验并列举样本空间；② 确认等可能性；③ 数出所求事件包含的基本事件数；④ 用古典概型公式计算。",
        "tips": "列举样本空间时按顺序写（先第一枚后第二枚），避免重复或遗漏。",
        "summary": "古典概型：$P(A)=\\frac{A包含的基本事件数}{基本事件总数}$，前提是有限、等可能。",
        "pitfalls": "把“正反”与“反正”当成同一事件，导致分母变成 $3$。",
        "question_type": 4,
        "difficulty": 1,
        "source": "母题模型：古典概型",
        "stage": "同步",
        "score": 10,
        "duration": 240,
        "kp": "基本事件计数",
        "tags": ["母题模型", "概率统计"],
    },
]

RELATIONS: list[dict] = [
    {"from": "母题-函数-01", "to": "变式-函数-01", "type": "变式", "change": "常数由 4 改为 9"},
    {"from": "母题-函数-01", "to": "变式-函数-02", "type": "变式", "change": "常数参数化为 a"},
    {"from": "母题-数列-02", "to": "变式-数列-01", "type": "变式", "change": "分母因子由相邻奇数改为相邻整数"},
    {"from": "母题-数列-01", "to": "2022-新高考Ⅰ卷-01", "type": "同类", "change": "不同考点，仅作关联示例"},
]


def _create_knowledge(db: Session) -> dict[str, KnowledgePoint]:
    kp_map: dict[str, KnowledgePoint] = {}
    for module_index, module in enumerate(KP_TREE, start=1):
        module_node = KnowledgePoint(
            name=module["name"], code=f"M{module_index:02d}", level=1, sort_order=module_index
        )
        db.add(module_node)
        db.flush()
        kp_map[module["name"]] = module_node

        for chapter_index, chapter in enumerate(module["children"], start=1):
            chapter_node = KnowledgePoint(
                name=chapter["name"],
                code=f"M{module_index:02d}-C{chapter_index:02d}",
                level=2,
                parent_id=module_node.id,
                sort_order=chapter_index,
                exam_trend=chapter.get("trend"),
            )
            db.add(chapter_node)
            db.flush()
            kp_map[chapter["name"]] = chapter_node

            for point_index, point in enumerate(chapter["children"], start=1):
                point_node = KnowledgePoint(
                    name=point["name"],
                    code=f"M{module_index:02d}-C{chapter_index:02d}-P{point_index:02d}",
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
                kp_map[point["name"]] = point_node

                for topic_index, topic_name in enumerate(point.get("children", []), start=1):
                    topic_node = KnowledgePoint(
                        name=topic_name,
                        code=f"M{module_index:02d}-C{chapter_index:02d}-P{point_index:02d}-T{topic_index:02d}",
                        level=4,
                        parent_id=point_node.id,
                        sort_order=topic_index,
                        exam_frequency=point.get("frequency"),
                        difficulty_range=point.get("difficulty_range"),
                    )
                    db.add(topic_node)
                    db.flush()
                    kp_map[topic_name] = topic_node
    return kp_map


def _get_or_create_tag(db: Session, name: str) -> Tag:
    tag = db.execute(select(Tag).where(Tag.name == name)).scalars().first()
    if tag is None:
        tag = Tag(name=name)
        db.add(tag)
        db.flush()
    return tag


def seed(db: Session) -> None:
    if db.execute(select(Question.id).limit(1)).first() is not None:
        return

    user = db.execute(select(User).where(User.id == 1)).scalars().first()
    if user is None:
        user = User(id=1, username="demo", nickname="演示学生", role="student", target_score=120)
        db.add(user)
        db.flush()

    kp_map = _create_knowledge(db)
    question_map: dict[str, Question] = {}

    for item in QUESTIONS:
        kp = kp_map.get(item["kp"])
        question = Question(
            code=item["code"],
            origin=item["origin"],
            stem=item["stem"],
            options=item.get("options"),
            answer=item["answer"],
            analysis=item.get("analysis"),
            board_content=item.get("board_content"),
            tips=item.get("tips"),
            summary=item.get("summary"),
            pitfalls=item.get("pitfalls"),
            question_type=item["question_type"],
            difficulty=item["difficulty"],
            year=item.get("year"),
            paper=item.get("paper"),
            region=item.get("region"),
            source=item.get("source"),
            stage=item.get("stage"),
            score=item.get("score"),
            duration=item.get("duration"),
            status=2,
            primary_kp_id=kp.id if kp else None,
        )
        db.add(question)
        if kp is not None:
            question.knowledge_points.append(kp)
        for tag_name in item.get("tags", []):
            question.tags.append(_get_or_create_tag(db, tag_name))
        db.flush()
        question_map[question.code] = question

    for relation in RELATIONS:
        source = question_map.get(relation["from"])
        target = question_map.get(relation["to"])
        if source is None or target is None:
            continue
        db.add(
            QuestionRelation(
                from_question_id=source.id,
                to_question_id=target.id,
                relation_type=relation["type"],
                change_point=relation["change"],
            )
        )

    # 演示组卷结果：真题 4 题，满分 20 分
    demo_paper = Paper(
        title="一轮复习 · 集合与复数基础卷",
        subtitle="自动组卷示例：单选 4 题，建议用时 20 分钟",
        stage="一轮",
        duration=20,
        created_by=user.id,
    )
    for index, code in enumerate(
        ("2022-新高考Ⅰ卷-01", "2023-新课标Ⅰ卷-01", "2021-新高考Ⅰ卷-01", "2022-新高考Ⅰ卷-02"),
        start=1,
    ):
        question = question_map.get(code)
        if question is None:
            continue
        demo_paper.items.append(
            PaperItem(
                question_id=question.id,
                question_type=question.question_type,
                section_order=1,
                order_no=index,
                score=5,
            )
        )
    if demo_paper.items:
        demo_paper.question_count = len(demo_paper.items)
        demo_paper.total_score = 5 * len(demo_paper.items)
        db.add(demo_paper)

    # 演示学习数据：错题、收藏、作答记录、学习计划
    demo_wrong = [
        ("2023-新课标Ⅰ卷-02", "计算失误", 0),
        ("2021-新高考Ⅰ卷-13", "知识漏洞", 1),
        ("母题-数列-02", "方法缺失", 0),
    ]
    for code, reason, mastery in demo_wrong:
        question = question_map.get(code)
        if question is None:
            continue
        db.add(WrongQuestion(user_id=user.id, question_id=question.id, reason=reason, mastery=mastery))

    for code in ("母题-函数-01", "母题-导数-01"):
        question = question_map.get(code)
        if question is None:
            continue
        db.add(Favorite(user_id=user.id, question_id=question.id, note="方法值得反复看"))

    demo_answers = [
        ("2022-新高考Ⅰ卷-01", "D", True, 70),
        ("2023-新课标Ⅰ卷-02", "B", False, 130),
        ("2020-全国Ⅰ卷-理-01", "D", True, 85),
    ]
    for code, answer, correct, duration in demo_answers:
        question = question_map.get(code)
        if question is None:
            continue
        db.add(
            UserAnswer(
                user_id=user.id,
                question_id=question.id,
                answer=answer,
                is_correct=correct,
                duration=duration,
            )
        )

    db.add(
        StudyPlan(
            user_id=user.id,
            title="一轮通关：集合与函数基础",
            stage="一轮",
            target_score=120,
            daily_goal=15,
            progress=35,
        )
    )

    db.commit()
