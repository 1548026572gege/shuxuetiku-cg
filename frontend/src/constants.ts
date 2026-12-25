export const ORIGINS = ['真题', '母题', '变式', '模拟'] as const

export const STAGES = ['同步', '一轮', '二轮', '三轮', '冲刺'] as const

export const DIFFICULTIES = [
  { value: 1, label: '基础' },
  { value: 2, label: '中档' },
  { value: 3, label: '较难' },
  { value: 4, label: '压轴' },
  { value: 5, label: '挑战' },
]

export const QUESTION_TYPES = [
  { value: 1, label: '单选题' },
  { value: 2, label: '多选题' },
  { value: 3, label: '填空题' },
  { value: 4, label: '解答题' },
  { value: 5, label: '证明题' },
  { value: 6, label: '应用题' },
]

export const MASTERY_LEVELS = [
  { value: 0, label: '未掌握' },
  { value: 1, label: '复习中' },
  { value: 2, label: '已掌握' },
]

export const WRONG_REASONS = ['知识漏洞', '审题失误', '计算失误', '方法缺失', '时间不足', '心态问题']

export const SECTION_ORDER: Record<number, number> = { 1: 1, 2: 2, 3: 3, 5: 4, 6: 5, 4: 6 }

export const PAPER_VERSIONS = [
  { value: 'question', label: '题目版' },
  { value: 'answer', label: '答案版' },
  { value: 'analysis', label: '解析版' },
]

export function difficultyLabel(value: number | null | undefined): string {
  return DIFFICULTIES.find((item) => item.value === value)?.label ?? '未标注'
}

export function masteryLabel(value: number): string {
  return MASTERY_LEVELS.find((item) => item.value === value)?.label ?? '未掌握'
}
