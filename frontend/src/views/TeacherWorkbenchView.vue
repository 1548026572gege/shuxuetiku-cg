<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import type { AuditQueueItem, LiteracyItem, PendingGradeItem, WeakPointItem } from '../api/types'

const router = useRouter()

// 指标卡数据：哪个接口失败就把对应卡片降级为「—」，不影响其它模块
const auditTotal = ref<number | null>(null)
const gradingTotal = ref<number | null>(null)
const questionTotal = ref<number | null>(null)
const weakTotal = ref<number | null>(null)

const audits = ref<AuditQueueItem[]>([])
const pendingGrades = ref<PendingGradeItem[]>([])
const weakPoints = ref<WeakPointItem[]>([])
const literacy = ref<LiteracyItem[]>([])

const loading = ref(true)
const notice = ref('')
const noticeError = ref(false)
const busyId = ref<number | null>(null)

// 待批改卡片带跳转目标，点击直达批改台
const metrics = computed<{ label: string; value: number | null; hint: string; to?: string }[]>(() => [
  { label: '待审内容', value: auditTotal.value, hint: 'AI / 人工产出的待审解析' },
  { label: '待批改作答', value: gradingTotal.value, hint: '解答题排队等待给分', to: '/grading' },
  { label: '题库题量', value: questionTotal.value, hint: '真题与母题合计' },
  { label: '薄弱考点', value: weakTotal.value, hint: '按薄弱分从高到低' },
])

function openMetric(item: { to?: string }) {
  if (item.to) void router.push(item.to)
}

function formatTime(value: string): string {
  return value.replace('T', ' ').slice(0, 16)
}

// 正确率按 0—1 返回，展示时换算成百分比；无作答显示「未测」
function percentText(rate: number | null): string {
  return rate === null ? '未测' : `${Math.round(rate * 100)}%`
}

function barWidth(rate: number | null): string {
  return `${rate === null ? 0 : Math.max(2, Math.round(rate * 100))}%`
}

function rateClass(rate: number | null): string {
  if (rate === null) return 'rate-none'
  if (rate >= 0.8) return 'rate-strong'
  if (rate >= 0.6) return 'rate-mid'
  return 'rate-weak'
}

function fillClass(rate: number | null): string {
  if (rate === null) return 'fill-none'
  if (rate >= 0.8) return 'fill-strong'
  if (rate >= 0.6) return 'fill-mid'
  return 'fill-weak'
}

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

async function loadQueue() {
  try {
    const data = await api.getAuditQueue({ status: 'pending', page: 1, page_size: 20 })
    audits.value = data.items
    auditTotal.value = data.total
  } catch {
    audits.value = []
    auditTotal.value = null
  }
}

async function loadGrading() {
  try {
    const data = await api.getPendingGrades({ page: 1, page_size: 5 })
    pendingGrades.value = data.items
    gradingTotal.value = data.total
  } catch {
    pendingGrades.value = []
    gradingTotal.value = null
  }
}

async function loadQuestionTotal() {
  try {
    const data = await api.getHome()
    questionTotal.value = data.question_total
  } catch {
    questionTotal.value = null
  }
}

async function loadWeakPoints() {
  try {
    const data = await api.getWeakPoints(5)
    weakPoints.value = data.items
    weakTotal.value = data.total
  } catch {
    weakPoints.value = []
    weakTotal.value = null
  }
}

async function loadLiteracy() {
  try {
    const data = await api.getLiteracyStats()
    literacy.value = data.items
  } catch {
    literacy.value = []
  }
}

// 通过时把内容写入题目「解析」字段，驳回只留审核痕迹
async function review(item: AuditQueueItem, approve: boolean) {
  if (busyId.value !== null) return
  busyId.value = item.id
  try {
    await api.reviewAudit(
      item.id,
      approve ? { approve: true, apply: true, target: 'analysis' } : { approve: false },
    )
    audits.value = audits.value.filter((row) => row.id !== item.id)
    if (auditTotal.value !== null) auditTotal.value = Math.max(0, auditTotal.value - 1)
    showNotice(approve ? `已通过并写入解析：${item.question_code}` : `已驳回：${item.question_code}`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    busyId.value = null
  }
}

onMounted(async () => {
  await Promise.all([loadQueue(), loadGrading(), loadQuestionTotal(), loadWeakPoints(), loadLiteracy()])
  loading.value = false
})
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">教师工作台</h1>
        <p class="page-subtitle">审核、批改、学情一页直达：待审解析裁决后立即写入题目，批改与薄弱点同步可查</p>
        <p class="muted small">演示环境：暂不区分教师角色，所有登录用户均可审核与批改</p>
      </div>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <section class="stat-grid">
      <article
        v-for="item in metrics"
        :key="item.label"
        class="stat-card card"
        :class="{ 'stat-card-link': item.to }"
        @click="openMetric(item)"
      >
        <span class="stat-label">{{ item.label }}</span>
        <strong class="stat-value">{{ item.value ?? '—' }}</strong>
        <span class="muted small">{{ item.hint }}</span>
      </article>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">待审内容</h2>
        <span class="muted small">通过即写入「解析」字段，驳回只留审核痕迹</span>
      </div>

      <p v-if="loading" class="loading">正在加载待审内容…</p>
      <div v-else-if="audits.length" class="card table-card">
        <table class="work-table">
          <thead>
            <tr>
              <th>题号</th>
              <th>题干摘要</th>
              <th>来源</th>
              <th>提交时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in audits" :key="item.id">
              <td class="code-cell">{{ item.question_code }}</td>
              <td class="stem-cell">{{ item.stem }}</td>
              <td>
                <span class="chip" :class="item.source === 'ai' ? 'chip-accent' : 'chip-primary'">
                  {{ item.source === 'ai' ? 'AI' : '人工' }}
                </span>
                <span class="chip">{{ item.output.startsWith('变式') ? '变式' : '解析' }}</span>
              </td>
              <td class="muted">{{ formatTime(item.created_at) }}</td>
              <td>
                <div class="row gap-6 action-cell">
                  <a
                    class="btn btn-sm"
                    :href="`/questions/${item.question_id}`"
                    target="_blank"
                    rel="noopener"
                  >
                    查看题目
                  </a>
                  <button
                    class="btn btn-sm btn-primary"
                    type="button"
                    :disabled="busyId === item.id"
                    @click="review(item, true)"
                  >
                    通过
                  </button>
                  <button
                    class="btn btn-sm"
                    type="button"
                    :disabled="busyId === item.id"
                    @click="review(item, false)"
                  >
                    驳回
                  </button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="empty empty-card card">暂无待审内容</p>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">待批改作答</h2>
        <RouterLink class="section-more" to="/grading">进入批改台 →</RouterLink>
      </div>

      <p v-if="loading" class="loading">正在加载待批改作答…</p>
      <div v-else-if="pendingGrades.length" class="card table-card">
        <table class="work-table">
          <thead>
            <tr>
              <th>学生</th>
              <th>题号</th>
              <th>满分</th>
              <th>提交时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in pendingGrades" :key="item.answer_id">
              <td>{{ item.student_name }}</td>
              <td class="code-cell">{{ item.question_code }}</td>
              <td>{{ item.max_score }} 分</td>
              <td class="muted">{{ formatTime(item.created_at) }}</td>
              <td>
                <RouterLink class="btn btn-sm" to="/grading">去批改</RouterLink>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="empty empty-card card">
        暂无待批改作答。学生提交解答题作答（含自评）后才会进入队列。
      </p>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">学情速览</h2>
        <span class="muted small">薄弱点按正确率缺口与未掌握错题计算</span>
      </div>

      <div class="insight-grid">
        <div class="card card-pad">
          <h3 class="mini-title">薄弱考点前 5</h3>
          <table v-if="weakPoints.length" class="weak-table">
            <thead>
              <tr>
                <th>考点</th>
                <th>正确率</th>
                <th>未掌握错题</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in weakPoints" :key="item.kp_id">
                <td>{{ item.kp_name }}</td>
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
              </tr>
            </tbody>
          </table>
          <p v-else class="muted small empty-inline">还没有作答数据，先做几道题再来看看</p>
        </div>

        <div class="card card-pad">
          <h3 class="mini-title">六维能力</h3>
          <div v-if="literacy.length" class="literacy-list">
            <div v-for="item in literacy" :key="item.name" class="literacy-row">
              <span class="literacy-name">{{ item.name }}</span>
              <div class="progress-track">
                <div class="progress-fill" :class="fillClass(item.rate)" :style="{ width: barWidth(item.rate) }" />
              </div>
              <span class="literacy-rate" :class="rateClass(item.rate)">{{ percentText(item.rate) }}</span>
            </div>
          </div>
          <p v-else class="muted small empty-inline">暂无能力维度数据</p>
        </div>
      </div>

      <div class="row insight-foot">
        <RouterLink class="btn btn-sm" to="/plan/weak-points">查看完整薄弱点清单 →</RouterLink>
      </div>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">批量导入</h2>
        <RouterLink class="section-more" to="/imports">进入题目导入 →</RouterLink>
      </div>
      <article class="card card-pad import-card">
        <p>
          在线导入：粘贴 LaTeX 试卷文本 → 解析成题目草稿 → 预览确认后写入题库，批次历史可回看与删除。
        </p>
        <div class="row gap-8">
          <RouterLink class="btn btn-primary btn-sm" to="/imports">进入题目导入</RouterLink>
          <span class="muted small">仅支持文本（单次 ≤ 2MB），zip 请本地解压后粘贴</span>
        </div>
        <p class="muted small">
          历史数据仍可用脚本导入：<code>backend/scripts/import_gaokaomath.py</code> 按年份与卷别整卷解析，
          <code>backend/scripts/import_gaokao_compilation.py</code> 逐年真题汇编（支持
          <code>--update</code> 就地回填），建议先加 <code>--dry-run</code> 预览，详见部署文档 8.4「真题导入（可选）」。
        </p>
      </article>
    </section>
  </div>
</template>

<style scoped>
.notice {
  margin-bottom: 14px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  border: 1px solid #cfe3d6;
  background: #f1f8f3;
  color: #23663f;
  font-size: 13.5px;
}

.notice-error {
  border-color: #f2d3cf;
  background: #fdf3f2;
  color: #b23c26;
}

.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 12px;
}

.stat-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 16px 20px;
}

.stat-card-link {
  cursor: pointer;
  transition: border-color 0.16s ease, transform 0.16s ease;
}

.stat-card-link:hover {
  border-color: #c8d6e5;
  transform: translateY(-1px);
}

.stat-label {
  font-size: 13px;
  color: var(--c-muted);
  letter-spacing: 0.04em;
}

.stat-value {
  font-family: var(--font-serif);
  font-size: 30px;
  line-height: 1.3;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.table-card {
  overflow-x: auto;
}

.work-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.5px;
}

.work-table th,
.work-table td {
  padding: 11px 16px;
  border-bottom: 1px solid var(--c-line);
  text-align: left;
  vertical-align: middle;
}

.work-table th {
  color: var(--c-muted);
  font-weight: 500;
  white-space: nowrap;
}

.work-table tr:last-child td {
  border-bottom: none;
}

.code-cell {
  font-family: var(--font-mono);
  font-size: 12.5px;
  color: var(--c-ink-soft);
  white-space: nowrap;
}

.stem-cell {
  min-width: 280px;
  line-height: 1.7;
  color: var(--c-ink-soft);
}

.action-cell {
  flex-wrap: nowrap;
}

.insight-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
}

.mini-title {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
  margin-bottom: 10px;
}

.weak-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.5px;
}

.weak-table th,
.weak-table td {
  padding: 8px 6px;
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

.literacy-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.literacy-row {
  display: grid;
  grid-template-columns: 88px 1fr 56px;
  align-items: center;
  gap: 10px;
}

.literacy-name {
  font-size: 13.5px;
  color: var(--c-ink-soft);
}

.literacy-rate {
  font-size: 13px;
  text-align: right;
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

.empty-inline {
  padding: 18px 0;
  text-align: center;
}

.insight-foot {
  justify-content: flex-end;
  margin-top: 12px;
}

.import-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  font-size: 13.5px;
  line-height: 1.9;
  color: var(--c-ink-soft);
}

.import-card code {
  font-family: var(--font-mono);
  font-size: 12.5px;
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  background: #eef1f5;
  color: var(--c-ink);
}

.empty-card {
  padding: 44px 24px;
}
</style>
