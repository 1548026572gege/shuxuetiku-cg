"""字典常量：题型、难度、来源、阶段、考点层级等。"""

QUESTION_TYPES: dict[int, str] = {
    1: "单选题",
    2: "多选题",
    3: "填空题",
    4: "解答题",
    5: "证明题",
    6: "应用题",
}

DIFFICULTY_LABELS: dict[int, str] = {
    1: "基础",
    2: "中档",
    3: "较难",
    4: "压轴",
    5: "挑战",
}

ORIGINS: tuple[str, ...] = ("真题", "母题", "变式", "模拟")

STAGES: tuple[str, ...] = ("同步", "一轮", "二轮", "三轮", "冲刺")

KP_LEVELS: dict[int, str] = {1: "模块", 2: "章节", 3: "考点", 4: "题型"}

RELATION_TYPES: tuple[str, ...] = ("母题", "变式", "真题", "同类")

MASTERY_LABELS: dict[int, str] = {0: "未掌握", 1: "复习中", 2: "已掌握"}

WRONG_REASONS: tuple[str, ...] = (
    "知识漏洞",
    "审题失误",
    "计算失误",
    "方法缺失",
    "时间不足",
    "心态问题",
)

QUESTION_STATUS: dict[int, str] = {0: "草稿", 1: "待审", 2: "已发布", 3: "已下线"}


def label(mapping: dict[int, str], value: int | None, default: str = "未标注") -> str:
    if value is None:
        return default
    return mapping.get(value, default)
