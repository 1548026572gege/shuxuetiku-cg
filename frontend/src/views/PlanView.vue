<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { StatsOverview, StudyPlan } from '../api/types'

const stats = ref<StatsOverview | null>(null)
const plans = ref<StudyPlan[]>([])
const loading = ref(true)
const error = ref('')
const creating = ref(false)

const metricCards = [
  { key: 'answered_total', label: '累计做题', suffix: '题' },
  { key: 'correct_rate', label: '正确率', suffix: '%' },
  { key: 'wrong_unmastered', label: '待攻克错题', suffix: '题' },
  { key: 'favorite_total', label: '收藏题目', suffix: '题' },
] as const

function metricValue(key: (typeof metricCards)[number]['key']): string {
  if (!stats.value) return '--'
  return String(stats.value[key])
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const [statsData, planData] = await Promise.all([api.getStats(), api.listPlans()])
    stats.value = statsData
    plans.value = planData
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function bump(plan: StudyPlan, delta: number) {
  const next = Math.min(100, Math.max(0, plan.progress + delta))
  try {
    const updated = await api.updatePlan(plan.id, next)
    plan.progress = updated.progress
  } catch (err) {
    error.value = (err as Error).message
  }
}

async function createPlan() {
  creating.value = true
  try {
    const plan = await api.createPlan({
      title: '冲刺计划：高频考点专项突破',
      stage: '二轮',
      target_score: 130,
      daily_goal: 20,
    })
    plans.value.unshift(plan)
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    creating.value = false
  }
}

async function removePlan(plan: StudyPlan) {
  try {
    await api.removePlan(plan.id)
    plans.value = plans.value.filter((item) => item.id !== plan.id)
  } catch (err) {
    error.value = (err as Error).message
  }
}

function formatDate(value: string | null): string {
  if (!value) return '—'
  return value.slice(0, 10)
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">学习计划与报告</h1>
        <p class="page-subtitle">按目标分数与复习阶段安排任务，用数据跟踪考点掌握度</p>
      </div>
      <div class="row gap-8">
        <RouterLink class="btn" to="/recommend">今日推荐</RouterLink>
        <RouterLink class="btn" to="/plan/weak-points">薄弱点清单</RouterLink>
        <RouterLink class="btn" to="/plan/report">学习报告 / 导出 PDF</RouterLink>
        <button class="btn btn-primary" :disabled="creating" @click="createPlan">新建学习计划</button>
      </div>
    </div>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载学习数据…</p>

    <template v-else>
      <div class="metric-grid">
        <div v-for="card in metricCards" :key="card.key" class="metric card">
          <span class="metric-label">{{ card.label }}</span>
          <div class="metric-value">
            <strong>{{ metricValue(card.key) }}</strong>
            <span>{{ card.suffix }}</span>
          </div>
        </div>
      </div>

      <div class="plan-layout">
        <section class="card card-pad plan-panel">
          <div class="section-head">
            <h2 class="section-title">我的学习计划</h2>
            <span class="muted small">{{ plans.length }} 个</span>
          </div>

          <div v-if="plans.length" class="plan-list">
            <article v-for="plan in plans" :key="plan.id" class="plan-item">
              <div class="row wrap gap-8">
                <h3 class="plan-title">{{ plan.title }}</h3>
                <span v-if="plan.stage" class="chip">{{ plan.stage }}</span>
                <span v-if="plan.target_score" class="chip chip-accent">目标 {{ plan.target_score }} 分</span>
                <span v-if="plan.daily_goal" class="chip">每日 {{ plan.daily_goal }} 题</span>
                <span class="spacer" />
                <span class="muted small">{{ formatDate(plan.start_date) }} 起</span>
              </div>

              <div class="progress-row">
                <div class="progress-track">
                  <div class="progress-fill" :style="{ width: `${plan.progress}%` }"></div>
                </div>
                <span class="progress-value">{{ plan.progress }}%</span>
              </div>

              <div class="row gap-8">
                <button class="btn btn-sm" @click="bump(plan, -10)">-10%</button>
                <button class="btn btn-sm" @click="bump(plan, 10)">+10%</button>
                <span class="spacer" />
                <button class="btn btn-sm btn-ghost" @click="removePlan(plan)">删除</button>
              </div>
            </article>
          </div>

          <p v-else class="empty">还没有学习计划，点击右上角“新建学习计划”开始。</p>
        </section>

        <section class="card card-pad mastery-panel">
          <div class="section-head">
            <h2 class="section-title">考点掌握度</h2>
          </div>

          <div v-if="stats?.mastery.length" class="mastery-list">
            <div v-for="item in stats.mastery" :key="item.kp_id" class="mastery-item">
              <div class="row gap-8">
                <RouterLink class="mastery-name" :to="`/questions?kp_id=${item.kp_id}`">{{ item.kp_name }}</RouterLink>
                <span class="spacer" />
                <span class="muted small">{{ item.mastered }}/{{ item.total }}</span>
              </div>
              <div class="progress-track thin">
                <div class="progress-fill" :style="{ width: `${item.rate}%` }"></div>
              </div>
            </div>
          </div>
          <p v-else class="empty">暂无错题数据，先做几道题吧。</p>
        </section>
      </div>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">最近作答</h2>
          <RouterLink class="section-more" to="/answers/history">全部作答历史 →</RouterLink>
        </div>

        <div v-if="stats?.recent_answers.length" class="card answer-table">
          <div v-for="answer in stats.recent_answers" :key="answer.id" class="answer-row">
            <span class="chip" :class="answer.is_correct ? 'chip-green' : 'chip-red'">
              {{ answer.is_correct ? '正确' : '错误' }}
            </span>
            <RouterLink class="answer-link" :to="`/questions/${answer.question_id}`">
              题目 #{{ answer.question_id }}
            </RouterLink>
            <span class="muted small">作答：{{ answer.answer ?? '—' }}</span>
            <span class="spacer" />
            <span class="muted small">{{ answer.duration ?? '—' }} 秒</span>
            <span class="muted small">{{ formatDate(answer.created_at) }}</span>
          </div>
        </div>
        <p v-else class="empty">暂无作答记录</p>
      </section>

      <section class="hint card">
        <h3 class="hint-title">错题复盘节奏建议</h3>
        <p>错题建议按 1 天、3 天、7 天、15 天的间隔重复重做：第一次重做确认能否独立完成，第二次关注方法是否稳定，第三次用变式题检验迁移，最后用同类真题验证掌握。</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.metric-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
  margin-bottom: 22px;
}

.metric {
  padding: 18px 20px;
}

.metric-label {
  font-size: 12.5px;
  color: var(--c-muted);
  letter-spacing: 0.04em;
}

.metric-value {
  display: flex;
  align-items: baseline;
  gap: 4px;
  margin-top: 6px;
}

.metric-value strong {
  font-family: var(--font-serif);
  font-size: 30px;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.metric-value span {
  font-size: 12px;
  color: var(--c-muted);
}

.plan-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.plan-list {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.plan-item {
  padding: 16px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fcfdfe;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.plan-title {
  font-size: 16px;
}

.progress-row {
  display: flex;
  align-items: center;
  gap: 10px;
}

.progress-track {
  flex: 1;
  height: 8px;
  border-radius: 999px;
  background: #eef1f5;
  overflow: hidden;
}

.progress-track.thin {
  height: 6px;
  margin-top: 6px;
}

.progress-fill {
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--c-primary) 0%, #4d86b3 100%);
  transition: width 0.3s ease;
}

.progress-value {
  font-size: 13px;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
  width: 42px;
  text-align: right;
}

.mastery-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.mastery-name {
  font-size: 14px;
  color: var(--c-ink-soft);
}

.mastery-name:hover {
  color: var(--c-primary);
  text-decoration: underline;
}

.answer-table {
  overflow: hidden;
}

.answer-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
  padding: 12px 20px;
  border-bottom: 1px solid var(--c-line);
}

.answer-row:last-child {
  border-bottom: none;
}

.answer-link {
  font-size: 14px;
  color: var(--c-primary);
}

.answer-link:hover {
  text-decoration: underline;
}

.hint {
  margin-top: 26px;
  padding: 18px 22px;
  background: var(--c-primary-soft);
  border-color: #d5e3f1;
}

.hint-title {
  font-size: 15px;
  color: var(--c-primary);
  margin-bottom: 6px;
}

.hint p {
  font-size: 13.5px;
  line-height: 1.9;
  color: var(--c-ink-soft);
}

@media (max-width: 900px) {
  .plan-layout {
    grid-template-columns: 1fr;
  }
}
</style>
