<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { api } from '../api'
import type { ExamRecord, StatsOverview, StudyPlan } from '../api/types'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const stats = ref<StatsOverview | null>(null)
const plans = ref<StudyPlan[]>([])
const records = ref<ExamRecord[]>([])
const loading = ref(true)
const error = ref('')
const today = new Date().toLocaleDateString('zh-CN')

// 按模块汇总考点掌握率，作为雷达图维度
const modules = computed(() => {
  const map = new Map<string, { total: number; mastered: number }>()
  for (const item of stats.value?.mastery ?? []) {
    const key = item.module_name ?? '其他'
    const entry = map.get(key) ?? { total: 0, mastered: 0 }
    entry.total += item.total
    entry.mastered += item.mastered
    map.set(key, entry)
  }
  return Array.from(map.entries())
    .map(([name, entry]) => ({
      name,
      rate: entry.total ? Math.round((entry.mastered / entry.total) * 100) : 0,
      total: entry.total,
    }))
    .sort((a, b) => b.total - a.total)
    .slice(0, 8)
})

const CENTER = 170
const RADIUS = 110

function polar(index: number, count: number, ratio: number): [number, number] {
  const angle = (Math.PI * 2 * index) / count - Math.PI / 2
  return [CENTER + RADIUS * ratio * Math.cos(angle), CENTER + RADIUS * ratio * Math.sin(angle)]
}

const radarPolygon = computed(() => {
  const list = modules.value
  if (list.length < 3) return ''
  return list
    .map((item, index) => polar(index, list.length, item.rate / 100).map((v) => v.toFixed(1)).join(','))
    .join(' ')
})

function ringPoints(ratio: number, count: number): string {
  return Array.from({ length: count }, (_, index) =>
    polar(index, count, ratio).map((v) => v.toFixed(1)).join(','),
  ).join(' ')
}

const topMastery = computed(() => (stats.value?.mastery ?? []).slice(0, 12))

function printReport() {
  window.print()
}

onMounted(async () => {
  document.body.classList.add('print-mode')
  try {
    const [statsData, planData, recordData] = await Promise.all([
      api.getStats(),
      api.listPlans(),
      api.listExamRecords(),
    ])
    stats.value = statsData
    plans.value = planData
    records.value = recordData
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
})

onUnmounted(() => document.body.classList.remove('print-mode'))
</script>

<template>
  <div class="container page report-page">
    <div class="report-toolbar">
      <div class="row gap-8">
        <RouterLink class="btn btn-sm" to="/plan">← 学习计划</RouterLink>
        <RouterLink class="btn btn-sm" to="/plan/weak-points">薄弱点清单</RouterLink>
      </div>
      <button class="btn btn-sm btn-primary" type="button" @click="printReport">打印 / 导出 PDF</button>
    </div>

    <p v-if="loading" class="loading">正在生成学习报告…</p>
    <p v-else-if="error" class="empty">{{ error }}</p>

    <div v-else-if="stats" class="report card card-pad">
      <header class="report-head">
        <div>
          <h1>学习报告</h1>
          <p class="muted small">{{ auth.user?.nickname || auth.user?.username }} · 生成于 {{ today }}</p>
        </div>
        <span class="brand-mark">∑</span>
      </header>

      <section class="metrics">
        <div class="metric"><strong>{{ stats.answered_total }}</strong><span>累计做题</span></div>
        <div class="metric"><strong>{{ stats.correct_total }}</strong><span>答对题数</span></div>
        <div class="metric"><strong>{{ stats.correct_rate }}%</strong><span>正确率</span></div>
        <div class="metric"><strong>{{ stats.wrong_total }}</strong><span>错题总数</span></div>
        <div class="metric"><strong>{{ stats.wrong_unmastered }}</strong><span>待攻克错题</span></div>
        <div class="metric"><strong>{{ stats.favorite_total }}</strong><span>收藏题目</span></div>
      </section>

      <section v-if="modules.length >= 3" class="report-section radar-section">
        <h2>模块掌握度雷达图</h2>
        <svg class="radar" :viewBox="`0 0 ${CENTER * 2} ${CENTER * 2}`" role="img" aria-label="模块掌握度雷达图">
          <polygon
            v-for="ratio in [0.25, 0.5, 0.75, 1]"
            :key="ratio"
            :points="ringPoints(ratio, modules.length)"
            class="radar-ring"
          />
          <line
            v-for="(item, index) in modules"
            :key="`axis-${item.name}`"
            :x1="CENTER"
            :y1="CENTER"
            :x2="polar(index, modules.length, 1)[0]"
            :y2="polar(index, modules.length, 1)[1]"
            class="radar-axis"
          />
          <polygon :points="radarPolygon" class="radar-value" />
          <text
            v-for="(item, index) in modules"
            :key="`label-${item.name}`"
            :x="polar(index, modules.length, 1.18)[0]"
            :y="polar(index, modules.length, 1.18)[1]"
            class="radar-label"
            text-anchor="middle"
          >
            {{ item.name }} {{ item.rate }}%
          </text>
        </svg>
      </section>

      <section class="report-section">
        <h2>考点掌握度（按题量前 12）</h2>
        <table class="report-table">
          <thead>
            <tr><th>考点</th><th>模块</th><th>题量</th><th>已掌握</th><th>掌握率</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in topMastery" :key="item.kp_id">
              <td>{{ item.kp_name }}</td>
              <td class="muted">{{ item.module_name ?? '—' }}</td>
              <td>{{ item.total }}</td>
              <td>{{ item.mastered }}</td>
              <td>
                <div class="rate-cell">
                  <div class="rate-bar"><span :style="{ width: `${item.rate}%` }" /></div>
                  <span>{{ item.rate }}%</span>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
        <p v-if="!topMastery.length" class="muted small">还没有掌握度数据，先做一些题吧</p>
      </section>

      <section class="report-section">
        <h2>整卷模拟成绩</h2>
        <table v-if="records.length" class="report-table">
          <thead>
            <tr><th>时间</th><th>试卷</th><th>客观题得分</th><th>用时</th></tr>
          </thead>
          <tbody>
            <tr v-for="record in records.slice(0, 10)" :key="record.id">
              <td class="muted">{{ record.created_at.slice(0, 10) }}</td>
              <td>{{ record.year }} · {{ record.paper }}</td>
              <td>{{ record.score }} / {{ record.total_score }}</td>
              <td>{{ record.duration ? `${Math.round(record.duration / 60)} 分钟` : '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="muted small">暂无模拟成绩</p>
      </section>

      <section class="report-section">
        <h2>学习计划完成情况</h2>
        <table v-if="plans.length" class="report-table">
          <thead>
            <tr><th>计划</th><th>阶段</th><th>目标分数</th><th>进度</th></tr>
          </thead>
          <tbody>
            <tr v-for="plan in plans" :key="plan.id">
              <td>{{ plan.title }}</td>
              <td class="muted">{{ plan.stage ?? '—' }}</td>
              <td>{{ plan.target_score ?? '—' }}</td>
              <td>{{ plan.progress }}%</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="muted small">暂无学习计划</p>
      </section>

      <footer class="report-foot muted small">
        数据来源：数学题库 · 作答记录、错题本、整卷模拟与学习计划；掌握率按错题复习进度估算。
      </footer>
    </div>
  </div>
</template>

<style scoped>
.report-toolbar {
  display: flex;
  justify-content: space-between;
  margin-bottom: 14px;
}

.report {
  max-width: 820px;
  margin: 0 auto;
}

.report-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 2px solid var(--c-primary);
  padding-bottom: 14px;
  margin-bottom: 18px;
}

.brand-mark {
  font-family: var(--font-serif);
  font-size: 30px;
  color: var(--c-primary);
}

.metrics {
  display: grid;
  grid-template-columns: repeat(6, 1fr);
  gap: 10px;
  text-align: center;
}

.metric strong {
  display: block;
  font-family: var(--font-serif);
  font-size: 24px;
  color: var(--c-primary);
}

.metric span {
  font-size: 12px;
  color: var(--c-muted);
}

.report-section {
  margin-top: 24px;
}

.report-section h2 {
  font-size: 16px;
  margin-bottom: 12px;
}

.radar-section {
  text-align: center;
}

.radar {
  width: 100%;
  max-width: 420px;
}

.radar-ring {
  fill: none;
  stroke: var(--c-line);
}

.radar-axis {
  stroke: var(--c-line);
}

.radar-value {
  fill: rgba(31, 78, 121, 0.25);
  stroke: var(--c-primary);
  stroke-width: 2;
}

.radar-label {
  font-size: 11px;
  fill: var(--c-ink-soft);
}

.report-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.report-table th,
.report-table td {
  padding: 8px 10px;
  border-bottom: 1px solid var(--c-line);
  text-align: left;
}

.report-table th {
  color: var(--c-muted);
  font-weight: 500;
}

.rate-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rate-bar {
  width: 120px;
  height: 6px;
  border-radius: 3px;
  background: var(--c-primary-soft);
  overflow: hidden;
}

.rate-bar span {
  display: block;
  height: 100%;
  background: var(--c-primary);
}

.report-foot {
  margin-top: 26px;
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
}

@media print {
  .report-toolbar {
    display: none;
  }

  .report {
    border: none;
    box-shadow: none;
    max-width: none;
  }

  .report-section {
    break-inside: avoid;
  }
}
</style>
