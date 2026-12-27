<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { Curve, CurvePoint, TracingStateItem, TracingModuleItem } from '../api/types'

const loading = ref(true)
const error = ref('')
const notice = ref('')
const items = ref<TracingStateItem[]>([])
const modules = ref<TracingModuleItem[]>([])
const rebuilding = ref(false)

// 分档顺序与后端 level_label 一致，用于计数 chips
const LEVELS = ['未测', '薄弱', '初步掌握', '较熟练', '已掌握'] as const

// 曲线图尺寸（SVG 用户坐标，随容器等比缩放）
const CHART_W = 620
const CHART_H = 170
const CHART_PAD_X = 34
const CHART_PAD_Y = 18
const CHART_GUIDES = [0.2, 0.5, 0.8]

const expandedId = ref<number | null>(null)
const curves = ref<Record<number, Curve | undefined>>({})
const curveLoading = ref(false)

const answeredCount = computed(() => items.value.filter((item) => item.attempts > 0).length)

const levelCounts = computed(() =>
  LEVELS.map((label) => ({
    label,
    count: items.value.filter((item) => item.level_label === label).length,
  })),
)

// 按模块分组，组内保持后端返回顺序（模块—章节—考点）
const groups = computed(() => {
  const result: { name: string; items: TracingStateItem[] }[] = []
  const index = new Map<string, { name: string; items: TracingStateItem[] }>()
  for (const item of items.value) {
    const name = item.module_name ?? '未归类'
    let group = index.get(name)
    if (!group) {
      group = { name, items: [] }
      index.set(name, group)
      result.push(group)
    }
    group.items.push(item)
  }
  return result
})

function percentText(prob: number): string {
  return `${Math.round(prob * 100)}%`
}

function accuracyText(accuracy: number | null): string {
  return accuracy === null ? '—' : `${Math.round(accuracy * 100)}%`
}

function barWidth(prob: number): string {
  return `${Math.max(2, Math.min(100, Math.round(prob * 100)))}%`
}

function levelClass(label: TracingStateItem['level_label']): string {
  if (label === '已掌握') return 'lv-mastered'
  if (label === '较熟练') return 'lv-skilled'
  if (label === '初步掌握') return 'lv-started'
  if (label === '薄弱') return 'lv-weak'
  return 'lv-none'
}

// 模块均值没有「未测」概念，按同一阈值着色
function probBand(prob: number): string {
  if (prob >= 0.8) return 'lv-mastered'
  if (prob >= 0.6) return 'lv-skilled'
  if (prob >= 0.4) return 'lv-started'
  return 'lv-weak'
}

function dateText(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function countAnswered(groupItems: TracingStateItem[]): number {
  return groupItems.filter((item) => item.attempts > 0).length
}

function chartX(index: number, total: number): number {
  if (total <= 1) return CHART_W / 2
  return CHART_PAD_X + ((CHART_W - CHART_PAD_X * 2) * index) / (total - 1)
}

function chartY(prob: number): number {
  return CHART_PAD_Y + (1 - prob) * (CHART_H - CHART_PAD_Y * 2)
}

function chartPath(points: CurvePoint[]): string {
  return points
    .map((point, index) => {
      const command = index === 0 ? 'M' : 'L'
      return `${command}${chartX(index, points.length).toFixed(1)},${chartY(point.prob).toFixed(1)}`
    })
    .join(' ')
}

// 当前展开考点的曲线：把坐标与文案一次算好，模板只做展示
interface ActiveChart {
  title: string
  currentText: string
  attempts: number
  correct: number
  path: string
  dots: { index: number; cx: number; cy: number; correct: boolean; label: string }[]
}

const activeChart = computed<ActiveChart | null>(() => {
  const kpId = expandedId.value
  if (kpId === null) return null
  const data = curves.value[kpId]
  const item = items.value.find((entry) => entry.kp_id === kpId)
  if (!data || !item || !data.points.length) return null
  return {
    title: `${item.kp_name} · 掌握曲线`,
    currentText: percentText(data.current),
    attempts: data.attempts,
    correct: data.correct,
    path: chartPath(data.points),
    dots: data.points.map((point, index) => ({
      index: point.index,
      cx: chartX(index, data.points.length),
      cy: chartY(point.prob),
      correct: point.correct,
      label: `第 ${point.index} 次作答${point.correct ? '（答对）' : '（答错）'}：${percentText(point.prob)}`,
    })),
  }
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.getTracingState()
    items.value = data.items
    modules.value = data.modules
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function toggleCurve(item: TracingStateItem) {
  if (expandedId.value === item.kp_id) {
    expandedId.value = null
    return
  }
  expandedId.value = item.kp_id
  if (curves.value[item.kp_id]) return
  curveLoading.value = true
  notice.value = ''
  try {
    const data = await api.getTracingCurve(item.kp_id)
    curves.value = { ...curves.value, [item.kp_id]: data }
  } catch (err) {
    notice.value = (err as Error).message
    expandedId.value = null
  } finally {
    curveLoading.value = false
  }
}

async function rebuild() {
  if (!window.confirm('将按全部历史作答重算所有考点的掌握概率，确定继续？')) return
  rebuilding.value = true
  notice.value = ''
  try {
    const result = await api.rebuildTracing()
    curves.value = {}
    expandedId.value = null
    await load()
    notice.value = `已重建：${result.states} 个考点状态、${result.snapshots} 条概率快照`
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    rebuilding.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">知识追踪</h1>
        <p class="page-subtitle">
          按 BKT 模型逐次更新每个考点的掌握概率，点击考点行展开掌握曲线，看清进步与反复
        </p>
      </div>
      <div class="row gap-8">
        <RouterLink class="btn" to="/plan/weak-points">薄弱点清单</RouterLink>
        <button class="btn" type="button" :disabled="rebuilding" @click="rebuild">
          {{ rebuilding ? '重建中…' : '重建追踪数据' }}
        </button>
      </div>
    </div>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在计算考点掌握概率…</p>

    <template v-else>
      <p v-if="notice" class="notice">{{ notice }}</p>

      <div class="level-chips">
        <span class="muted small">共 {{ items.length }} 个考点，已测 {{ answeredCount }} 个</span>
        <span
          v-for="entry in levelCounts"
          :key="entry.label"
          class="chip chip-level"
          :class="levelClass(entry.label)"
        >
          {{ entry.label }} <strong>{{ entry.count }}</strong>
        </span>
      </div>

      <section v-if="answeredCount === 0" class="card empty-card">
        <p class="empty-title">还没有作答记录</p>
        <p class="muted">
          先去练习几道题，掌握概率会随作答更新；做过的整卷客观题也会自动计入。
        </p>
        <RouterLink class="btn btn-primary" to="/questions">去练习</RouterLink>
      </section>

      <section class="card card-pad module-panel">
        <div class="section-head">
          <h2 class="section-title">模块平均掌握度</h2>
          <span class="muted small">按模块内 level3 考点概率取平均，未测考点按初始 30% 计</span>
        </div>

        <div class="module-grid">
          <div v-for="module in modules" :key="module.module_name" class="module-item">
            <div class="row gap-8">
              <span class="module-name">{{ module.module_name }}</span>
              <span class="spacer" />
              <strong class="module-value">{{ percentText(module.avg_prob) }}</strong>
            </div>
            <div class="progress-track">
              <div
                class="progress-fill"
                :class="probBand(module.avg_prob)"
                :style="{ width: barWidth(module.avg_prob) }"
              />
            </div>
            <span class="muted small">覆盖 {{ module.kp_count }} 个考点</span>
          </div>
        </div>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">考点掌握概率</h2>
          <span class="muted small">点击任一行展开该考点的掌握曲线</span>
        </div>

        <div class="card table-card">
          <table class="tracing-table">
            <thead>
              <tr>
                <th>考点</th>
                <th>掌握概率</th>
                <th>作答数</th>
                <th>正确率</th>
                <th>最近更新</th>
              </tr>
            </thead>
            <tbody v-for="group in groups" :key="group.name">
              <tr class="group-row">
                <td colspan="5">
                  <span class="group-name">{{ group.name }}</span>
                  <span class="muted small">
                    {{ group.items.length }} 个考点 · 已测 {{ countAnswered(group.items) }} 个
                  </span>
                </td>
              </tr>
              <template v-for="item in group.items" :key="item.kp_id">
                <tr class="kp-row" :class="{ open: expandedId === item.kp_id }" @click="toggleCurve(item)">
                  <td class="kp-name">
                    <span class="caret">{{ expandedId === item.kp_id ? '▾' : '▸' }}</span>
                    {{ item.kp_name }}
                  </td>
                  <td>
                    <div class="prob-cell">
                      <div class="prob-bar">
                        <span
                          class="prob-fill"
                          :class="levelClass(item.level_label)"
                          :style="{ width: barWidth(item.prob) }"
                        />
                      </div>
                      <strong class="prob-text" :class="levelClass(item.level_label)">
                        {{ percentText(item.prob) }}
                      </strong>
                      <span class="level-tag" :class="levelClass(item.level_label)">
                        {{ item.level_label }}
                      </span>
                    </div>
                  </td>
                  <td class="num">{{ item.attempts }}</td>
                  <td class="num">{{ accuracyText(item.accuracy) }}</td>
                  <td class="muted">{{ dateText(item.updated_at) }}</td>
                </tr>

                <tr v-if="expandedId === item.kp_id" class="curve-row">
                  <td colspan="5">
                    <div v-if="curveLoading && !activeChart" class="muted small">曲线加载中…</div>
                    <div v-else-if="activeChart" class="curve-panel">
                      <div class="curve-head">
                        <span class="curve-title">{{ activeChart.title }}</span>
                        <span class="muted small">
                          当前掌握概率 <strong>{{ activeChart.currentText }}</strong>
                          · 样本 {{ activeChart.attempts }} 次作答（答对 {{ activeChart.correct }} 次）
                        </span>
                      </div>
                      <svg
                        class="curve-chart"
                        :viewBox="`0 0 ${CHART_W} ${CHART_H}`"
                        role="img"
                        :aria-label="activeChart.title"
                      >
                        <g v-for="guide in CHART_GUIDES" :key="guide">
                          <line
                            class="guide-line"
                            :x1="CHART_PAD_X"
                            :x2="CHART_W - CHART_PAD_X"
                            :y1="chartY(guide)"
                            :y2="chartY(guide)"
                          />
                          <text class="guide-label" x="2" :y="chartY(guide) - 3">
                            {{ Math.round(guide * 100) }}%
                          </text>
                        </g>
                        <path class="curve-line" :d="activeChart.path" />
                        <circle
                          v-for="dot in activeChart.dots"
                          :key="dot.index"
                          class="curve-dot"
                          :class="dot.correct ? 'dot-correct' : 'dot-wrong'"
                          :cx="dot.cx"
                          :cy="dot.cy"
                          r="3.6"
                        >
                          <title>{{ dot.label }}</title>
                        </circle>
                      </svg>
                      <p class="muted small curve-note">
                        横轴为作答顺序（绿点答对、红点答错），纵轴为作答后的掌握概率；概率越低说明该考点越需要补。
                      </p>
                    </div>
                    <p v-else class="muted small">该考点还没有作答记录，先练几道题就会生成曲线。</p>
                  </td>
                </tr>
              </template>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.notice {
  margin-bottom: 14px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: var(--c-primary-soft);
  color: var(--c-primary);
  font-size: 13.5px;
}

.level-chips {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  margin-bottom: 16px;
}

.chip-level {
  font-variant-numeric: tabular-nums;
}

.chip-level strong {
  font-family: var(--font-serif);
  font-size: 14px;
}

.empty-card {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 40px 24px;
  margin-bottom: 24px;
  text-align: center;
}

.empty-title {
  font-size: 17px;
  color: var(--c-ink-soft);
}

.module-panel {
  margin-bottom: 8px;
}

.module-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 16px;
  margin-top: 6px;
}

.module-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 16px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fcfdfe;
}

.module-name {
  font-size: 14px;
  color: var(--c-ink-soft);
}

.module-value {
  font-family: var(--font-serif);
  font-size: 20px;
  font-variant-numeric: tabular-nums;
}

.progress-track {
  height: 6px;
  border-radius: 999px;
  background: #eef1f5;
  overflow: hidden;
}

.progress-fill {
  height: 100%;
  border-radius: 999px;
  transition: width 0.3s ease;
}

.table-card {
  overflow-x: auto;
}

.tracing-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.5px;
}

.tracing-table th,
.tracing-table td {
  padding: 11px 16px;
  border-bottom: 1px solid var(--c-line);
  text-align: left;
  white-space: nowrap;
}

.tracing-table th {
  color: var(--c-muted);
  font-weight: 500;
}

.group-row td {
  background: #f7f9fb;
  color: var(--c-ink-soft);
  font-weight: 600;
}

.group-name {
  margin-right: 10px;
}

.kp-row {
  cursor: pointer;
  transition: background 0.15s ease;
}

.kp-row:hover {
  background: var(--c-primary-soft);
}

.kp-row.open {
  background: var(--c-primary-soft);
}

.caret {
  display: inline-block;
  width: 14px;
  color: var(--c-muted);
}

.prob-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}

.prob-bar {
  width: 110px;
  height: 6px;
  border-radius: 3px;
  background: #eef1f5;
  overflow: hidden;
}

.prob-fill {
  display: block;
  height: 100%;
  border-radius: 3px;
}

.prob-text {
  font-family: var(--font-serif);
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}

.level-tag {
  font-size: 12px;
}

.num {
  font-variant-numeric: tabular-nums;
}

.curve-row td {
  background: #fbfcfd;
  padding: 14px 18px 18px;
}

.curve-panel {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.curve-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 6px 14px;
}

.curve-title {
  font-size: 14px;
  color: var(--c-ink-soft);
}

.curve-chart {
  width: 100%;
  max-width: 680px;
  height: auto;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fff;
}

.guide-line {
  stroke: var(--c-line);
  stroke-dasharray: 4 4;
  stroke-width: 1;
}

.guide-label {
  fill: var(--c-muted);
  font-size: 9px;
}

.curve-line {
  fill: none;
  stroke: var(--c-primary);
  stroke-width: 2;
  stroke-linejoin: round;
  stroke-linecap: round;
}

.curve-dot {
  stroke: #fff;
  stroke-width: 1.2;
}

.dot-correct {
  fill: var(--c-green);
}

.dot-wrong {
  fill: var(--c-red);
}

.curve-note {
  max-width: 680px;
}

/* 掌握概率分档配色：文字、进度条与 chips 共用 */
.lv-mastered {
  color: var(--c-green);
}

.prob-fill.lv-mastered {
  background: var(--c-green);
}

.lv-skilled {
  color: var(--c-accent);
}

.prob-fill.lv-skilled {
  background: var(--c-accent);
}

.lv-started {
  color: var(--c-primary);
}

.prob-fill.lv-started {
  background: var(--c-primary);
}

.lv-weak {
  color: var(--c-red);
}

.prob-fill.lv-weak {
  background: var(--c-red);
}

.lv-none {
  color: var(--c-muted);
}

.prob-fill.lv-none {
  background: var(--c-line-strong);
}

.progress-fill.lv-mastered {
  background: var(--c-green);
}

.progress-fill.lv-skilled {
  background: var(--c-accent);
}

.progress-fill.lv-started {
  background: var(--c-primary);
}

.progress-fill.lv-weak {
  background: var(--c-red);
}

.chip.chip-level.lv-mastered {
  background: var(--c-green-soft);
}

.chip.chip-level.lv-skilled {
  background: var(--c-accent-soft);
}

.chip.chip-level.lv-started {
  background: var(--c-primary-soft);
}

.chip.chip-level.lv-weak {
  background: var(--c-red-soft);
}

.chip.chip-level.lv-none {
  background: #eef1f5;
}
</style>
