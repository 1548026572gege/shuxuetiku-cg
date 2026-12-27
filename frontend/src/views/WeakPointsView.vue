<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { LiteracyItem, WeakPointItem } from '../api/types'

const literacy = ref<LiteracyItem[]>([])
const weakPoints = ref<WeakPointItem[]>([])
const total = ref(0)
const loading = ref(true)
const error = ref('')

// 正确率按 0—1 返回，展示时换算成百分比；无作答显示「未测」
function percentText(rate: number | null): string {
  return rate === null ? '未测' : `${Math.round(rate * 100)}%`
}

function barWidth(rate: number | null): string {
  return `${rate === null ? 0 : Math.max(2, Math.round(rate * 100))}%`
}

function levelClass(level: LiteracyItem['level']): string {
  if (level === '强') return 'level-strong'
  if (level === '中') return 'level-mid'
  if (level === '弱') return 'level-weak'
  return 'level-none'
}

function rateClass(rate: number | null): string {
  if (rate === null) return 'rate-none'
  if (rate >= 0.8) return 'rate-strong'
  if (rate >= 0.6) return 'rate-mid'
  return 'rate-weak'
}

// 条形填充与文字分级共用同一套阈值，颜色区分强弱
function fillClass(rate: number | null): string {
  if (rate === null) return 'fill-none'
  if (rate >= 0.8) return 'fill-strong'
  if (rate >= 0.6) return 'fill-mid'
  return 'fill-weak'
}

onMounted(async () => {
  loading.value = true
  error.value = ''
  try {
    const [literacyData, weakData] = await Promise.all([api.getLiteracyStats(), api.getWeakPoints(20)])
    literacy.value = literacyData.items
    weakPoints.value = weakData.items
    total.value = weakData.total
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">薄弱点清单</h1>
        <p class="page-subtitle">按考点聚合作答正确率、未掌握错题与复习进度，定位最该补的地方</p>
      </div>
      <div class="row gap-8">
        <RouterLink class="btn" to="/plan">← 学习计划</RouterLink>
        <RouterLink class="btn" to="/plan/report">学习报告</RouterLink>
        <RouterLink class="btn" to="/tracing">知识追踪 →</RouterLink>
      </div>
    </div>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在统计考点掌握度…</p>

    <template v-else>
      <section class="card card-pad literacy-panel">
        <div class="section-head">
          <h2 class="section-title">能力维度</h2>
          <span class="muted small">基于考点素养标注与你的作答/错题统计</span>
        </div>

        <div class="literacy-grid">
          <div v-for="item in literacy" :key="item.name" class="literacy-item">
            <div class="row gap-8">
              <span class="literacy-name">{{ item.name }}</span>
              <span class="spacer" />
              <span class="chip" :class="levelClass(item.level)">{{ item.level }}</span>
            </div>
            <div class="row gap-8 literacy-rate">
              <strong :class="rateClass(item.rate)">{{ percentText(item.rate) }}</strong>
              <span class="muted small">作答 {{ item.attempts }} 题</span>
            </div>
            <div class="progress-track">
              <div class="progress-fill" :class="fillClass(item.rate)" :style="{ width: barWidth(item.rate) }" />
            </div>
          </div>
        </div>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">薄弱考点</h2>
          <span class="muted small">共 {{ total }} 个考点，按薄弱分从高到低</span>
        </div>

        <div v-if="weakPoints.length" class="card table-card">
          <table class="weak-table">
            <thead>
              <tr>
                <th>考点</th>
                <th>所属模块</th>
                <th>作答数</th>
                <th>正确率</th>
                <th>未掌握错题</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in weakPoints" :key="item.kp_id">
                <td>{{ item.kp_name }}</td>
                <td class="muted">{{ item.module_name ?? '—' }}</td>
                <td>{{ item.attempts }}</td>
                <td>
                  <div class="rate-cell">
                    <div class="rate-bar">
                      <span :class="fillClass(item.rate)" :style="{ width: barWidth(item.rate) }" />
                    </div>
                    <span :class="rateClass(item.rate)">{{ percentText(item.rate) }}</span>
                  </div>
                </td>
                <td>
                  <span :class="item.wrong_unmastered ? 'wrong-count' : 'muted'">
                    {{ item.wrong_unmastered }}
                  </span>
                </td>
                <td>
                  <RouterLink class="btn btn-sm" :to="`/questions?kp_id=${item.kp_id}`">练这个考点</RouterLink>
                </td>
              </tr>
            </tbody>
          </table>
        </div>

        <p v-else class="empty empty-card card">还没有足够的作答数据，先做几道题再来看看</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.literacy-panel {
  margin-bottom: 8px;
}

.literacy-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 16px;
  margin-top: 6px;
}

.literacy-item {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 16px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fcfdfe;
}

.literacy-name {
  font-size: 14px;
  color: var(--c-ink-soft);
}

.literacy-rate strong {
  font-family: var(--font-serif);
  font-size: 22px;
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

.level-strong {
  background: var(--c-green);
  border-color: var(--c-green);
  color: #fff;
}

.level-mid {
  background: var(--c-accent);
  border-color: var(--c-accent);
  color: #fff;
}

.level-weak {
  background: var(--c-red);
  border-color: var(--c-red);
  color: #fff;
}

.level-none {
  background: #eef1f5;
  color: var(--c-muted);
}

.fill-strong {
  background: var(--c-green);
}

.fill-mid {
  background: var(--c-accent);
}

.fill-weak {
  background: var(--c-red);
}

.fill-none {
  background: transparent;
}

.rate-strong {
  color: var(--c-green);
}

.rate-mid {
  color: var(--c-accent);
}

.rate-weak {
  color: var(--c-red);
}

.rate-none {
  color: var(--c-muted);
}

.table-card {
  overflow-x: auto;
}

.weak-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.5px;
}

.weak-table th,
.weak-table td {
  padding: 11px 16px;
  border-bottom: 1px solid var(--c-line);
  text-align: left;
  white-space: nowrap;
}

.weak-table th {
  color: var(--c-muted);
  font-weight: 500;
}

.weak-table tr:last-child td {
  border-bottom: none;
}

.rate-cell {
  display: flex;
  align-items: center;
  gap: 8px;
}

.rate-bar {
  width: 90px;
  height: 6px;
  border-radius: 3px;
  background: #eef1f5;
  overflow: hidden;
}

.rate-bar span {
  display: block;
  height: 100%;
  border-radius: 3px;
}

.wrong-count {
  color: var(--c-red);
  font-weight: 600;
}

.empty-card {
  padding: 56px 24px;
}
</style>
