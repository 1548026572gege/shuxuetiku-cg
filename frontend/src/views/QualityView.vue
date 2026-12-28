<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type {
  CalibrateResult,
  DifficultySuggestion,
  PageResult,
  QualityIssueItem,
  QualityOverview,
} from '../api/types'

// 9 类异常与中文名，顺序与后端 ISSUE_KINDS 一致
const KINDS = [
  { value: 'no_answer', label: '缺答案' },
  { value: 'no_analysis', label: '缺解析' },
  { value: 'short_analysis', label: '解析过短' },
  { value: 'option_anomaly', label: '选项异常' },
  { value: 'stem_residue', label: '题干残留标记' },
  { value: 'figure_missing', label: '缺配图' },
  { value: 'difficulty_mismatch', label: '难度与实测不符' },
  { value: 'duplicate_stem', label: '题干重复' },
  { value: 'answer_unmachineable', label: '答案不可机判' },
]

// 难度中文名，与 constants.DIFFICULTY_LABELS 一致
const DIFFICULTY_LABELS: Record<number, string> = {
  1: '基础',
  2: '中档',
  3: '较难',
  4: '压轴',
  5: '挑战',
}

const overview = ref<QualityOverview | null>(null)
const overviewError = ref('')

// 异常清单：默认落在「缺解析」，已有数据时打开即有内容
const kind = ref('no_analysis')
const issues = ref<PageResult<QualityIssueItem>>({ items: [], total: 0, page: 1, page_size: 20 })
const issuesLoading = ref(false)
const issuesError = ref('')

// 难度校准建议
const suggestions = ref<DifficultySuggestion[]>([])
const suggestionsLoading = ref(false)
const suggestionsError = ref('')
const selected = ref<number[]>([])
const preview = ref<CalibrateResult | null>(null)
const previewing = ref(false)
const applying = ref(false)

const notice = ref('')
const noticeError = ref(false)

const issuePages = computed(() =>
  Math.max(1, Math.ceil(issues.value.total / issues.value.page_size)),
)
// 分布条按最大值归一，最小的可见项也留 2% 宽度
const difficultyPeak = computed(() =>
  Math.max(1, ...(overview.value?.difficulty_dist.map((item) => item.count) ?? [1])),
)
const typePeak = computed(() =>
  Math.max(1, ...(overview.value?.type_dist.map((item) => item.count) ?? [1])),
)
const selectedSet = computed(() => new Set(selected.value))
const allSelected = computed(
  () => suggestions.value.length > 0 && selected.value.length === suggestions.value.length,
)
const previewTotal = computed(() => preview.value?.changes.length ?? 0)

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

function percentText(ratio: number | null | undefined, digits = 1): string {
  if (ratio === null || ratio === undefined) return '—'
  return `${(ratio * 100).toFixed(digits)}%`
}

function barWidth(count: number, peak: number): string {
  return `${Math.max(count > 0 ? 2 : 0, Math.round((count / peak) * 100))}%`
}

function difficultyText(level: number): string {
  return `${level} ${DIFFICULTY_LABELS[level] ?? ''}`.trim()
}

async function loadOverview() {
  overviewError.value = ''
  try {
    overview.value = await api.getQualityOverview()
  } catch (err) {
    overview.value = null
    overviewError.value = (err as Error).message
  }
}

async function loadIssues(page = issues.value.page) {
  issuesLoading.value = true
  issuesError.value = ''
  try {
    issues.value = await api.getQualityIssues({ kind: kind.value, page, page_size: 20 })
  } catch (err) {
    issues.value = { items: [], total: 0, page: 1, page_size: 20 }
    issuesError.value = (err as Error).message
  } finally {
    issuesLoading.value = false
  }
}

async function loadSuggestions() {
  suggestionsLoading.value = true
  suggestionsError.value = ''
  try {
    suggestions.value = await api.getDifficultySuggestions(200)
    // 刷新后只保留仍存在的勾选项
    const alive = new Set(suggestions.value.map((item) => item.question_id))
    selected.value = selected.value.filter((id) => alive.has(id))
  } catch (err) {
    suggestions.value = []
    suggestionsError.value = (err as Error).message
  } finally {
    suggestionsLoading.value = false
  }
}

async function changeKind() {
  await loadIssues(1)
}

function toggleOne(questionId: number) {
  const current = selectedSet.value
  selected.value = current.has(questionId)
    ? selected.value.filter((id) => id !== questionId)
    : [...selected.value, questionId]
}

function toggleAll() {
  selected.value = allSelected.value
    ? []
    : suggestions.value.map((item) => item.question_id)
}

// 预览：dry_run=true 只取新旧对照，不写库
async function previewCalibration() {
  if (!selected.value.length) {
    showNotice('请先勾选要校准的题目', true)
    return
  }
  previewing.value = true
  try {
    const result = await api.calibrateDifficulty({
      question_ids: selected.value,
      dry_run: true,
    })
    if (!result.changes.length) {
      showNotice('所选题目的实测正确率与当前难度一致，无需调整')
      return
    }
    preview.value = result
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    previewing.value = false
  }
}

function closePreview() {
  if (applying.value) return
  preview.value = null
}

// 确认执行：dry_run=false 真正改写难度并留版本快照
async function applyCalibration() {
  if (!preview.value || applying.value) return
  applying.value = true
  try {
    const result = await api.calibrateDifficulty({
      question_ids: preview.value.changes.map((item) => item.question_id),
      dry_run: false,
    })
    preview.value = null
    selected.value = []
    showNotice(`已更新 ${result.updated} 道题的难度，跳过 ${result.skipped} 道`)
    await Promise.all([loadSuggestions(), loadOverview()])
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    applying.value = false
  }
}

onMounted(async () => {
  await Promise.all([loadOverview(), loadIssues(1), loadSuggestions()])
})
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">质量看板</h1>
        <p class="page-subtitle">
          题库口径下的数据质量一览：分布、缺口与 9 类异常逐题可查，难度按实测正确率给出校准建议（默认只预览，确认后才写入）
        </p>
        <p class="muted small">
          统计口径：只统计已发布题目；实测正确率来自客观题作答记录，样本 ≥5 条才建议校准
        </p>
      </div>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>
    <p v-if="overviewError" class="notice notice-error">概况加载失败：{{ overviewError }}</p>

    <section class="stat-grid">
      <article class="stat-card card">
        <span class="stat-label">题目总数</span>
        <strong class="stat-value">{{ overview ? overview.question_total : '—' }}</strong>
        <span class="muted small">已发布题目</span>
      </article>
      <article class="stat-card card">
        <span class="stat-label">配图覆盖率</span>
        <strong class="stat-value">
          {{ overview ? percentText(overview.figure_coverage.ratio) : '—' }}
        </strong>
        <span class="muted small">
          {{ overview ? `${overview.figure_coverage.with_figure} 道有配图` : '配图记录占比' }}
        </span>
      </article>
      <article class="stat-card card">
        <span class="stat-label">客观题可机判率</span>
        <strong class="stat-value">
          {{ overview ? percentText(overview.answer_machineable.ratio) : '—' }}
        </strong>
        <span class="muted small">
          {{
            overview
              ? `${overview.answer_machineable.machineable} / ${overview.answer_machineable.objective_total} 道`
              : '答案能自动判对错的占比'
          }}
        </span>
      </article>
      <article class="stat-card card">
        <span class="stat-label">缺答案</span>
        <strong class="stat-value" :class="{ 'value-warn': overview?.answer_missing }">
          {{ overview ? overview.answer_missing : '—' }}
        </strong>
        <span class="muted small">答案为空或仅剩空白</span>
      </article>
      <article class="stat-card card">
        <span class="stat-label">缺解析</span>
        <strong class="stat-value" :class="{ 'value-warn': overview?.analysis_missing }">
          {{ overview ? overview.analysis_missing : '—' }}
        </strong>
        <span class="muted small">解析为空</span>
      </article>
      <article class="stat-card card">
        <span class="stat-label">考点未挂</span>
        <strong class="stat-value" :class="{ 'value-warn': overview?.kp_unlinked }">
          {{ overview ? overview.kp_unlinked : '—' }}
        </strong>
        <span class="muted small">未挂知识点的题</span>
      </article>
      <article class="stat-card card">
        <span class="stat-label">有实测正确率的题</span>
        <strong class="stat-value">{{ overview ? overview.answer_stats.measured_questions : '—' }}</strong>
        <span class="muted small">
          {{ overview ? `已有 ${overview.answer_stats.answered_questions} 道题被作答` : '客观题作答 ≥3 条' }}
        </span>
      </article>
    </section>

    <div class="dist-grid">
      <section class="card card-pad">
        <div class="dist-head">
          <h2 class="mini-title">难度分布</h2>
          <span class="muted small">按 1—5 级，宽度为该级占最大值的比例</span>
        </div>
        <p v-if="!overview" class="loading">正在加载…</p>
        <ul v-else class="bar-list">
          <li v-for="item in overview.difficulty_dist" :key="item.difficulty" class="bar-row">
            <span class="bar-label">{{ difficultyText(item.difficulty) }}</span>
            <div class="bar-track">
              <span class="bar-fill" :style="{ width: barWidth(item.count, difficultyPeak) }" />
            </div>
            <span class="bar-value">{{ item.count }}</span>
            <span class="bar-share">
              {{ overview.question_total ? percentText(item.count / overview.question_total) : '—' }}
            </span>
          </li>
        </ul>
      </section>

      <section class="card card-pad">
        <div class="dist-head">
          <h2 class="mini-title">题型分布</h2>
          <span class="muted small">
            年份覆盖 {{ overview?.year_coverage.min ?? '—' }}—{{ overview?.year_coverage.max ?? '—' }}
            <template v-if="overview?.year_coverage.empty_years.length">
              ，空档 {{ overview.year_coverage.empty_years.length }} 年
            </template>
          </span>
        </div>
        <p v-if="!overview" class="loading">正在加载…</p>
        <ul v-else class="bar-list">
          <li v-for="item in overview.type_dist" :key="item.question_type" class="bar-row">
            <span class="bar-label">{{ item.label }}</span>
            <div class="bar-track">
              <span class="bar-fill fill-accent" :style="{ width: barWidth(item.count, typePeak) }" />
            </div>
            <span class="bar-value">{{ item.count }}</span>
            <span class="bar-share">
              {{ overview.question_total ? percentText(item.count / overview.question_total) : '—' }}
            </span>
          </li>
        </ul>
      </section>
    </div>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">异常清单</h2>
        <span class="muted small">只读检测，逐题跳转处理</span>
      </div>

      <div class="filter-bar card">
        <div class="field kind-field">
          <label class="field-label">异常类型</label>
          <select v-model="kind" class="select" @change="changeKind">
            <option v-for="option in KINDS" :key="option.value" :value="option.value">
              {{ option.label }}
            </option>
          </select>
        </div>
        <span class="muted small">
          当前类型共 {{ issues.total }} 道题<template v-if="issues.total">，第 {{ issues.page }} / {{ issuePages }} 页</template>
        </span>
        <span class="spacer" />
        <button class="btn btn-sm" type="button" :disabled="issuesLoading" @click="loadIssues(issues.page)">
          刷新
        </button>
      </div>

      <p v-if="issuesError" class="empty">加载失败：{{ issuesError }}</p>
      <p v-else-if="issuesLoading" class="loading">正在加载异常清单…</p>

      <div v-else-if="issues.items.length" class="card table-card">
        <table class="work-table">
          <thead>
            <tr>
              <th>题号</th>
              <th>题干摘要</th>
              <th>原因</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="item in issues.items" :key="item.question_id">
              <td class="code-cell">{{ item.code }}</td>
              <td class="stem-cell">{{ item.stem_excerpt }}</td>
              <td><span class="chip chip-accent">{{ item.reason }}</span></td>
              <td>
                <RouterLink class="btn btn-sm" :to="`/questions/${item.question_id}`">查看题目</RouterLink>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="empty empty-card card">该类异常暂无记录</p>

      <nav v-if="issuePages > 1" class="pager">
        <button class="btn btn-sm" :disabled="issues.page <= 1" @click="loadIssues(issues.page - 1)">
          上一页
        </button>
        <span class="muted small">{{ issues.page }} / {{ issuePages }}</span>
        <button
          class="btn btn-sm"
          :disabled="issues.page >= issuePages"
          @click="loadIssues(issues.page + 1)"
        >
          下一页
        </button>
      </nav>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">难度校准建议</h2>
        <span class="muted small">
          正确率 ≥85%→1、≥70%→2、≥50%→3、≥30%→4、其余→5；只列建议与当前不同的题
        </span>
      </div>

      <p v-if="suggestionsError" class="empty">加载失败：{{ suggestionsError }}</p>
      <p v-else-if="suggestionsLoading" class="loading">正在加载难度建议…</p>

      <template v-else-if="suggestions.length">
        <div class="card table-card">
          <table class="work-table">
            <thead>
              <tr>
                <th class="check-col">
                  <input
                    type="checkbox"
                    :checked="allSelected"
                    :aria-label="allSelected ? '取消全选' : '全选'"
                    @change="toggleAll"
                  />
                </th>
                <th>题号</th>
                <th>当前难度</th>
                <th>建议难度</th>
                <th>实测正确率</th>
                <th>样本数</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in suggestions" :key="item.question_id">
                <td class="check-col">
                  <input
                    type="checkbox"
                    :checked="selectedSet.has(item.question_id)"
                    :aria-label="`选择 ${item.code}`"
                    @change="toggleOne(item.question_id)"
                  />
                </td>
                <td class="code-cell">
                  <RouterLink class="code-link" :to="`/questions/${item.question_id}`">
                    {{ item.code }}
                  </RouterLink>
                </td>
                <td>{{ difficultyText(item.current) }}</td>
                <td>
                  <span class="chip chip-primary">{{ difficultyText(item.suggested) }}</span>
                </td>
                <td class="num-cell">{{ percentText(item.accuracy) }}</td>
                <td class="num-cell">{{ item.sample }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <div class="row wrap gap-8 calibrate-foot">
          <span class="muted small">已选 {{ selected.length }} 道</span>
          <button class="btn btn-sm btn-ghost" type="button" @click="selected = []">清空选择</button>
          <span class="spacer" />
          <button
            class="btn btn-primary btn-sm"
            type="button"
            :disabled="previewing || !selected.length"
            @click="previewCalibration"
          >
            {{ previewing ? '预览中…' : '预览变更' }}
          </button>
        </div>
        <p class="muted small calibrate-hint">
          预览不写库；确认执行后按新难度写入 `question.difficulty`，并为每题保存一条内容版本快照。
        </p>
      </template>
      <p v-else class="empty empty-card card">
        暂无需校准的题目。客观作答样本达到 5 条后才会出现在这里。
      </p>
    </section>

    <div v-if="preview" class="modal-mask" @click.self="closePreview">
      <div class="modal card">
        <h2 class="modal-title">确认难度校准</h2>
        <p class="muted small">
          共 {{ previewTotal }} 道题将调整难度，其余 {{ preview.skipped }} 道跳过（样本不足或无需调整）
        </p>
        <div class="modal-table">
          <table class="work-table">
            <thead>
              <tr>
                <th>题号</th>
                <th>原难度</th>
                <th>新难度</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="change in preview.changes" :key="change.question_id">
                <td class="code-cell">{{ change.code }}</td>
                <td>{{ change.old }}</td>
                <td><strong>{{ change.new }}</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
        <div class="row gap-8 modal-foot">
          <span class="spacer" />
          <button class="btn btn-sm" type="button" :disabled="applying" @click="closePreview">取消</button>
          <button class="btn btn-sm btn-primary" type="button" :disabled="applying" @click="applyCalibration">
            {{ applying ? '执行中…' : '确认执行' }}
          </button>
        </div>
      </div>
    </div>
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

.dist-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 14px;
  margin-top: 16px;
}

.dist-head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 12px;
}

.mini-title {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
}

.bar-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.bar-row {
  display: grid;
  grid-template-columns: 62px 1fr 56px 48px;
  align-items: center;
  gap: 10px;
}

.bar-label {
  font-size: 13.5px;
  color: var(--c-ink-soft);
  white-space: nowrap;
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

.bar-fill.fill-accent {
  background: var(--c-accent);
}

.bar-value {
  font-size: 13px;
  text-align: right;
  font-variant-numeric: tabular-nums;
  color: var(--c-ink-soft);
}

.bar-share {
  font-size: 12.5px;
  text-align: right;
  color: var(--c-muted);
  font-variant-numeric: tabular-nums;
}

.filter-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  padding: 14px 18px;
  margin-bottom: 14px;
}

.kind-field {
  width: 200px;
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

.code-link:hover {
  color: var(--c-primary);
  text-decoration: underline;
}

.stem-cell {
  min-width: 280px;
  line-height: 1.7;
  color: var(--c-ink-soft);
}

.check-col {
  width: 42px;
  text-align: center;
}

.num-cell {
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-top: 14px;
}

.calibrate-foot {
  margin-top: 12px;
}

.calibrate-hint {
  margin-top: 6px;
}

.empty-card {
  padding: 44px 24px;
}

.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(27, 36, 48, 0.42);
}

.modal {
  width: 100%;
  max-width: 520px;
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.modal-title {
  font-size: 18px;
}

.modal-table {
  max-height: 320px;
  overflow: auto;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
}

.modal-foot {
  margin-top: 4px;
}
</style>
