<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { AnalyticsOverview, TopListsOut, TrendPoint, TrendsOut } from '../api/types'

// 难度中文名，与 constants.DIFFICULTY_LABELS 一致
const DIFFICULTY_LABELS: Record<number, string> = {
  1: '基础',
  2: '中档',
  3: '较难',
  4: '压轴',
  5: '挑战',
}

// 趋势可切换的天数，与后端 7—90 的区间一致
const TREND_OPTIONS = [7, 14, 30]

const overview = ref<AnalyticsOverview | null>(null)
const overviewError = ref('')

const trends = ref<TrendsOut | null>(null)
const trendsError = ref('')
const trendsLoading = ref(false)
const trendDays = ref(14)

const top = ref<TopListsOut | null>(null)
const topError = ref('')

// 分布条与榜单条按各自最大值归一
const difficultyPeak = computed(() =>
  Math.max(1, ...(overview.value?.bank.difficulty_dist.map((item) => item.count) ?? [1])),
)
const yearPeak = computed(() => Math.max(1, ...(top.value?.year_top.map((item) => item.count) ?? [1])))
const paperPeak = computed(() =>
  Math.max(1, ...(top.value?.paper_top.map((item) => item.count) ?? [1])),
)
const kpPeak = computed(() => Math.max(1, ...(top.value?.kp_top.map((item) => item.count) ?? [1])))
const wrongPeak = computed(() =>
  Math.max(1, ...(top.value?.wrong_top.map((item) => item.wrong_count) ?? [1])),
)

// 趋势柱高按区间最大作答量归一，答对占比在柱内用绿色细条表示
const trendPeak = computed(() =>
  Math.max(1, ...(trends.value?.answer_series.map((item) => item.count) ?? [1])),
)
const trendTotal = computed(
  () => trends.value?.answer_series.reduce((sum, item) => sum + item.count, 0) ?? 0,
)
const trendCorrect = computed(
  () => trends.value?.answer_series.reduce((sum, item) => sum + (item.correct ?? 0), 0) ?? 0,
)
const trendRate = computed(() =>
  trendTotal.value ? trendCorrect.value / trendTotal.value : null,
)

function percentText(ratio: number | null | undefined, digits = 1): string {
  if (ratio === null || ratio === undefined) return '—'
  return `${(ratio * 100).toFixed(digits)}%`
}

// 平均分这类可能为空的数值：无数据时显示占位符
function scoreText(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : String(value)
}

function barWidth(count: number, peak: number): string {
  return `${Math.max(count > 0 ? 2 : 0, Math.round((count / peak) * 100))}%`
}

// 柱高：0 不显示，最小值 4% 保证可见
function barHeight(count: number, peak: number): string {
  return count > 0 ? `${Math.max(4, Math.round((count / peak) * 100))}%` : '0%'
}

// 柱内绿色细条的高度 = 当日答对数占作答数的比例
function correctShare(point: TrendPoint): string {
  if (!point.count) return '0%'
  return `${Math.round(((point.correct ?? 0) / point.count) * 100)}%`
}

function shortDate(value: string): string {
  return value.slice(5)
}

// 30 天时日期标签隔 5 天显示一次，避免挤压
function showDateLabel(index: number): boolean {
  return trendDays.value <= 14 || index % 5 === 0
}

function tipText(point: TrendPoint): string {
  return `${point.date}：作答 ${point.count} 题，答对 ${point.correct ?? 0} 题`
}

async function loadOverview() {
  overviewError.value = ''
  try {
    overview.value = await api.getAnalyticsOverview()
  } catch (err) {
    overview.value = null
    overviewError.value = (err as Error).message
  }
}

async function loadTrends(days = trendDays.value) {
  trendsLoading.value = true
  trendsError.value = ''
  try {
    trends.value = await api.getAnalyticsTrends(days)
    trendDays.value = days
  } catch (err) {
    trends.value = null
    trendsError.value = (err as Error).message
  } finally {
    trendsLoading.value = false
  }
}

async function loadTop() {
  topError.value = ''
  try {
    top.value = await api.getAnalyticsTop(10)
  } catch (err) {
    top.value = null
    topError.value = (err as Error).message
  }
}

onMounted(async () => {
  await Promise.all([loadOverview(), loadTrends(14), loadTop()])
})
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">数据看板</h1>
        <p class="page-subtitle">
          题库规模、学习使用与今日运营一屏总览：近 7 日与自然日趋势、Top 榜与待办队列
        </p>
        <p class="muted small">
          统计口径：题库只计已发布题目；使用指标取全站记录，7 日按含今日的 7 个自然日计；
          全部为只读聚合，不改动任何业务数据
        </p>
      </div>
    </div>

    <p v-if="overviewError" class="notice notice-error">概况加载失败：{{ overviewError }}</p>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">题库</h2>
        <span class="muted small">已发布题目的规模与结构</span>
      </div>
      <div class="stat-grid">
        <article class="stat-card card">
          <span class="stat-label">题目总量</span>
          <strong class="stat-value">{{ overview ? overview.bank.question_total : '—' }}</strong>
          <span class="muted small">已发布题目</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">真题</span>
          <strong class="stat-value">{{ overview ? overview.bank.real_total : '—' }}</strong>
          <span class="muted small">高考真题与联考卷</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">变式 / 母题</span>
          <strong class="stat-value">{{ overview ? overview.bank.variant_total : '—' }}</strong>
          <span class="muted small">母题与变式合计</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">考点数</span>
          <strong class="stat-value">{{ overview ? overview.bank.kp_total : '—' }}</strong>
          <span class="muted small">知识体系节点</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">配图覆盖率</span>
          <strong class="stat-value">{{ overview ? percentText(overview.bank.figure_ratio) : '—' }}</strong>
          <span class="muted small">有配图题目占比</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">难度分布</span>
          <ul v-if="overview" class="mini-bars">
            <li v-for="item in overview.bank.difficulty_dist" :key="item.difficulty" class="mini-row">
              <span class="mini-label">{{ DIFFICULTY_LABELS[item.difficulty] }}</span>
              <div class="mini-track">
                <span class="mini-fill" :style="{ width: barWidth(item.count, difficultyPeak) }" />
              </div>
              <span class="mini-value">{{ item.count }}</span>
            </li>
          </ul>
          <span v-else class="muted small">正在加载…</span>
        </article>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">学习使用</h2>
        <span class="muted small">用户与作答规模、错题收藏、模拟考试与待办队列</span>
      </div>
      <div class="stat-grid">
        <article class="stat-card card">
          <span class="stat-label">注册用户</span>
          <strong class="stat-value">{{ overview ? overview.usage.user_total : '—' }}</strong>
          <span class="muted small">累计注册账号</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">7 日活跃</span>
          <strong class="stat-value">{{ overview ? overview.usage.active_users_7d : '—' }}</strong>
          <span class="muted small">近 7 日有作答的用户</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">作答总数</span>
          <strong class="stat-value">{{ overview ? overview.usage.answers_total : '—' }}</strong>
          <span class="muted small">近 7 日 {{ overview ? overview.usage.answers_7d : '—' }} 条</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">7 日正确率</span>
          <strong class="stat-value">{{ overview ? percentText(overview.usage.correct_rate_7d) : '—' }}</strong>
          <span class="muted small">只计客观作答</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">未掌握错题</span>
          <strong class="stat-value">{{ overview ? overview.usage.wrong_unmastered : '—' }}</strong>
          <span class="muted small">未掌握与复习中</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">收藏数</span>
          <strong class="stat-value">{{ overview ? overview.usage.favorites_total : '—' }}</strong>
          <span class="muted small">全站收藏记录</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">模拟考试</span>
          <strong class="stat-value">{{ overview ? overview.usage.exam_records_total : '—' }}</strong>
          <span class="muted small">
            平均分 {{ overview ? scoreText(overview.usage.exam_avg_score) : '—' }} 分
          </span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">待批改</span>
          <strong class="stat-value" :class="{ 'value-warn': overview?.usage.pending_grading }">
            {{ overview ? overview.usage.pending_grading : '—' }}
          </strong>
          <span class="muted small">解答题待人工批改</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">待审核</span>
          <strong class="stat-value" :class="{ 'value-warn': overview?.usage.pending_audit }">
            {{ overview ? overview.usage.pending_audit : '—' }}
          </strong>
          <span class="muted small">内容审核队列</span>
        </article>
        <article class="stat-card card">
          <span class="stat-label">AI 已配置用户</span>
          <strong class="stat-value">{{ overview ? overview.usage.ai_users : '—' }}</strong>
          <span class="muted small">已填 API Key 的账号</span>
        </article>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">趋势</h2>
        <div class="trend-switch">
          <button
            v-for="option in TREND_OPTIONS"
            :key="option"
            type="button"
            class="btn btn-sm"
            :class="{ 'btn-primary': trendDays === option }"
            :disabled="trendsLoading"
            @click="loadTrends(option)"
          >
            近 {{ option }} 天
          </button>
        </div>
      </div>

      <p v-if="trendsError" class="empty">趋势加载失败：{{ trendsError }}</p>
      <div v-else class="card card-pad">
        <div class="trend-head">
          <span class="muted small">
            近 {{ trendDays }} 日作答 {{ trendTotal }} 题，答对 {{ trendCorrect }} 题，
            正确率 {{ percentText(trendRate) }}
          </span>
          <span class="trend-legend">
            <i class="legend-block" /> 作答量
            <i class="legend-block legend-correct" /> 答对占比
          </span>
        </div>
        <p v-if="trendsLoading" class="loading">正在加载趋势…</p>
        <p v-else-if="!trends || !trendTotal" class="empty">所选区间暂无作答记录</p>
        <div v-else class="trend-chart">
          <div
            v-for="(point, index) in trends.answer_series"
            :key="point.date"
            class="trend-col"
          >
            <div class="trend-bar-wrap">
              <div class="trend-bar" :style="{ height: barHeight(point.count, trendPeak) }">
                <span class="trend-correct" :style="{ height: correctShare(point) }" />
                <span class="trend-tip">{{ tipText(point) }}</span>
              </div>
            </div>
            <span class="trend-date">
              {{ showDateLabel(index) ? shortDate(point.date) : '' }}
            </span>
          </div>
        </div>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">Top 榜</h2>
        <span class="muted small">题量取已发布题目，考点正确率来自客观作答实测</span>
      </div>

      <p v-if="topError" class="empty">榜单加载失败：{{ topError }}</p>
      <div v-else class="top-grid">
        <section class="card card-pad">
          <h3 class="mini-title">年份题量 Top 10</h3>
          <ul v-if="top?.year_top.length" class="bar-list">
            <li v-for="item in top.year_top" :key="item.year" class="bar-row">
              <span class="bar-label">{{ item.year }} 年</span>
              <div class="bar-track">
                <span class="bar-fill" :style="{ width: barWidth(item.count, yearPeak) }" />
              </div>
              <span class="bar-value">{{ item.count }}</span>
            </li>
          </ul>
          <p v-else class="empty">{{ top ? '暂无数据' : '正在加载…' }}</p>
        </section>

        <section class="card card-pad">
          <h3 class="mini-title">卷别 Top 10</h3>
          <ul v-if="top?.paper_top.length" class="bar-list">
            <li v-for="item in top.paper_top" :key="item.paper" class="bar-row">
              <span class="bar-label paper-label">{{ item.paper }}</span>
              <div class="bar-track">
                <span class="bar-fill fill-accent" :style="{ width: barWidth(item.count, paperPeak) }" />
              </div>
              <span class="bar-value">{{ item.count }}</span>
            </li>
          </ul>
          <p v-else class="empty">{{ top ? '暂无数据' : '正在加载…' }}</p>
        </section>

        <section class="card card-pad">
          <h3 class="mini-title">高频考点 Top 10</h3>
          <ul v-if="top?.kp_top.length" class="bar-list">
            <li v-for="item in top.kp_top" :key="item.id" class="bar-row kp-row">
              <span class="bar-label kp-label">{{ item.name }}</span>
              <div class="bar-track">
                <span class="bar-fill" :style="{ width: barWidth(item.count, kpPeak) }" />
              </div>
              <span class="bar-value">{{ item.count }}</span>
              <span class="bar-share">{{ percentText(item.correct_rate) }}</span>
            </li>
          </ul>
          <p v-else class="empty">{{ top ? '暂无数据' : '正在加载…' }}</p>
        </section>

        <section class="card card-pad">
          <h3 class="mini-title">错题最多 Top 10</h3>
          <ul v-if="top?.wrong_top.length" class="bar-list">
            <li v-for="item in top.wrong_top" :key="item.question_id" class="bar-row wrong-row">
              <RouterLink class="bar-label code-link" :to="`/questions/${item.question_id}`">
                {{ item.code }}
              </RouterLink>
              <div class="bar-track">
                <span class="bar-fill fill-warn" :style="{ width: barWidth(item.wrong_count, wrongPeak) }" />
              </div>
              <span class="bar-value">{{ item.wrong_count }}</span>
            </li>
          </ul>
          <p v-else class="empty">{{ top ? '暂无数据' : '正在加载…' }}</p>
        </section>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">今日运营</h2>
        <span class="muted small">今日新增与活跃、班级作业与导入批次</span>
      </div>
      <div class="ops-grid">
        <article class="ops-card card">
          <span class="stat-label">今日新增用户</span>
          <strong class="ops-value">{{ overview ? overview.ops.today_new_users : '—' }}</strong>
        </article>
        <article class="ops-card card">
          <span class="stat-label">今日作答</span>
          <strong class="ops-value">{{ overview ? overview.ops.today_answers : '—' }}</strong>
        </article>
        <article class="ops-card card">
          <span class="stat-label">今日活跃</span>
          <strong class="ops-value">{{ overview ? overview.ops.today_active_users : '—' }}</strong>
        </article>
        <article class="ops-card card">
          <span class="stat-label">班级数</span>
          <strong class="ops-value">{{ overview ? overview.ops.class_total : '—' }}</strong>
        </article>
        <article class="ops-card card">
          <span class="stat-label">作业数</span>
          <strong class="ops-value">{{ overview ? overview.ops.assignment_total : '—' }}</strong>
        </article>
        <article class="ops-card card">
          <span class="stat-label">提交数</span>
          <strong class="ops-value">{{ overview ? overview.ops.submission_total : '—' }}</strong>
        </article>
        <article class="ops-card card">
          <span class="stat-label">导入批次</span>
          <strong class="ops-value">{{ overview ? overview.ops.import_batches : '—' }}</strong>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.notice {
  margin-bottom: 14px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  border: 1px solid #f2d3cf;
  background: #fdf3f2;
  color: #b23c26;
  font-size: 13.5px;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 12px;
}

.stat-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 16px 20px;
}

.stat-label {
  font-size: 13px;
  color: var(--c-muted);
  letter-spacing: 0.04em;
}

.stat-value {
  font-family: var(--font-serif);
  font-size: 28px;
  line-height: 1.3;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.value-warn {
  color: var(--c-red);
}

.mini-bars {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-top: 4px;
}

.mini-row {
  display: grid;
  grid-template-columns: 34px 1fr 52px;
  align-items: center;
  gap: 8px;
}

.mini-label {
  font-size: 12px;
  color: var(--c-ink-soft);
  white-space: nowrap;
}

.mini-track {
  height: 6px;
  border-radius: 999px;
  background: #eef1f5;
  overflow: hidden;
}

.mini-fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--c-primary);
}

.mini-value {
  font-size: 12px;
  text-align: right;
  color: var(--c-muted);
  font-variant-numeric: tabular-nums;
}

.trend-switch {
  display: flex;
  gap: 6px;
}

.trend-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 14px;
}

.trend-legend {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--c-muted);
}

.legend-block {
  display: inline-block;
  width: 10px;
  height: 10px;
  border-radius: 2px;
  background: var(--c-primary);
}

.legend-correct {
  margin-left: 10px;
  background: #3f9c6d;
}

.trend-chart {
  display: flex;
  align-items: flex-end;
  gap: 6px;
  min-height: 200px;
}

.trend-col {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
}

.trend-bar-wrap {
  display: flex;
  align-items: flex-end;
  width: 100%;
  height: 160px;
}

.trend-bar {
  position: relative;
  width: 100%;
  border-radius: 3px 3px 0 0;
  background: var(--c-primary);
  display: flex;
  align-items: flex-end;
  transition: height 0.25s ease;
}

.trend-correct {
  display: block;
  width: 100%;
  background: #3f9c6d;
}

.trend-tip {
  position: absolute;
  bottom: calc(100% + 6px);
  left: 50%;
  transform: translateX(-50%);
  padding: 4px 8px;
  border-radius: 6px;
  background: rgba(27, 36, 48, 0.9);
  color: #fff;
  font-size: 12px;
  white-space: nowrap;
  opacity: 0;
  pointer-events: none;
  transition: opacity 0.15s ease;
  z-index: 5;
}

.trend-bar:hover .trend-tip {
  opacity: 1;
}

.trend-date {
  font-size: 11px;
  color: var(--c-muted);
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.top-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(340px, 1fr));
  gap: 14px;
}

.mini-title {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
  margin-bottom: 12px;
}

.bar-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.bar-row {
  display: grid;
  grid-template-columns: 108px 1fr 56px;
  align-items: center;
  gap: 10px;
}

.kp-row {
  grid-template-columns: 140px 1fr 56px 52px;
}

.bar-label {
  font-size: 13px;
  color: var(--c-ink-soft);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.kp-label {
  font-size: 12.5px;
}

.paper-label {
  font-size: 12.5px;
}

.trend-head + .loading,
.card-pad .loading {
  padding: 18px 0;
}

.bar-track {
  height: 8px;
  border-radius: 999px;
  background: #eef1f5;
  overflow: hidden;
}

.bar-fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--c-primary);
  transition: width 0.3s ease;
}

.fill-accent {
  background: var(--c-accent);
}

.fill-warn {
  background: var(--c-red);
}

.bar-value {
  font-size: 13px;
  text-align: right;
  color: var(--c-ink-soft);
  font-variant-numeric: tabular-nums;
}

.bar-share {
  font-size: 12.5px;
  text-align: right;
  color: var(--c-muted);
  font-variant-numeric: tabular-nums;
}

.code-link {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--c-ink-soft);
}

.code-link:hover {
  color: var(--c-primary);
  text-decoration: underline;
}

.ops-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(130px, 1fr));
  gap: 10px;
}

.ops-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 13px 16px;
}

.ops-value {
  font-family: var(--font-serif);
  font-size: 22px;
  line-height: 1.3;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}
</style>
