<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import type { GradeHistoryItem, GradeSummary, PageResult, PendingGradeItem } from '../api/types'
import MathText from '../components/MathText.vue'

type TabKey = 'pending' | 'history'

// 题型下拉：只有主观题需要人工批改，value=0 表示全部
const TYPE_OPTIONS = [
  { value: 0, label: '全部题型' },
  { value: 4, label: '解答（4）' },
  { value: 5, label: '证明（5）' },
  { value: 6, label: '应用（6）' },
]

const route = useRoute()
const router = useRouter()

const tab = ref<TabKey>('pending')
const notice = ref('')
const noticeError = ref(false)

// 统计条
const summary = ref<GradeSummary | null>(null)

// 筛选条件：keywordInput 是输入框内容，keyword 是点查询后才生效的值
const typeFilter = ref(0)
const keywordInput = ref('')
const keyword = ref('')
// 按试卷筛选（从班级作业「去批改」带过来，形如 2023-天津卷），清除后看全部作答
const paperFilter = ref(String(route.query.paper ?? '').trim())

// 待批改队列
const data = ref<PageResult<PendingGradeItem>>({ items: [], total: 0, page: 1, page_size: 20 })
const page = ref(1)
const loading = ref(true)
const error = ref('')
const busyId = ref<number | null>(null)

// 批改历史
const history = ref<PageResult<GradeHistoryItem>>({ items: [], total: 0, page: 1, page_size: 20 })
const historyPage = ref(1)
const historyLoading = ref(false)
const historyError = ref('')

// 每题的分数与评语草稿，按作答 id 存放
// score 可能是字符串也可能是数字：type="number" 的输入框 v-model 会自动转成数字
const drafts = reactive<Record<number, { score: string | number; comment: string }>>({})
// 折叠状态：AI 批改建议、参考答案、解析
const aiOpen = reactive<Record<number, boolean>>({})
const answerOpen = reactive<Record<number, boolean>>({})
const analysisOpen = reactive<Record<number, boolean>>({})

const totalPages = computed(() => Math.max(1, Math.ceil(data.value.total / data.value.page_size)))
const historyPages = computed(() =>
  Math.max(1, Math.ceil(history.value.total / history.value.page_size)),
)

function draftOf(item: PendingGradeItem): { score: string | number; comment: string } {
  if (!drafts[item.answer_id]) drafts[item.answer_id] = { score: '', comment: '' }
  return drafts[item.answer_id]
}

function queryParams(target: number) {
  return {
    page: target,
    page_size: 20,
    question_type: typeFilter.value || undefined,
    keyword: keyword.value || undefined,
    paper: paperFilter.value || undefined,
  }
}

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

async function loadSummary() {
  try {
    summary.value = await api.getGradingSummary()
  } catch {
    summary.value = null
  }
}

async function load(target = page.value) {
  loading.value = true
  error.value = ''
  try {
    data.value = await api.getPendingGrades(queryParams(target))
    page.value = target
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function loadHistory(target = historyPage.value) {
  historyLoading.value = true
  historyError.value = ''
  try {
    history.value = await api.getGradingHistory(queryParams(target))
    historyPage.value = target
  } catch (err) {
    historyError.value = (err as Error).message
  } finally {
    historyLoading.value = false
  }
}

// 回车或点「查询」触发：关键字生效，两个 Tab 都从第一页重新拉
async function applyFilter() {
  keyword.value = keywordInput.value.trim()
  page.value = 1
  historyPage.value = 1
  await Promise.all([load(1), loadHistory(1), loadSummary()])
}

function resetFilter() {
  if (!keywordInput.value && !typeFilter.value && !paperFilter.value) return
  keywordInput.value = ''
  typeFilter.value = 0
  paperFilter.value = ''
  void applyFilter()
  if (route.query.paper) {
    // 同步去掉地址栏里的试卷参数，刷新后不再带上筛选
    void router.replace({ query: { ...route.query, paper: undefined } })
  }
}

// 清除试卷筛选：回到全部作答
function clearPaperFilter() {
  paperFilter.value = ''
  void applyFilter()
  if (route.query.paper) {
    void router.replace({ query: { ...route.query, paper: undefined } })
  }
}

async function switchTab(next: TabKey) {
  if (tab.value === next) return
  tab.value = next
  notice.value = ''
  if (next === 'pending') {
    await load()
  } else {
    await loadHistory()
  }
}

async function goPage(next: number) {
  await load(next)
}

async function goHistoryPage(next: number) {
  await loadHistory(next)
}

async function submit(item: PendingGradeItem) {
  if (busyId.value !== null) return
  const draft = draftOf(item)
  // 输入框可能是数字态，统一按字符串取原始文本再转数字
  const rawScore = String(draft.score ?? '').trim()
  const score = Number(rawScore)
  if (rawScore === '' || Number.isNaN(score)) {
    showNotice('请先填写分数', true)
    return
  }
  if (score < 0 || score > item.max_score) {
    showNotice(`分数需在 0—${item.max_score} 之间`, true)
    return
  }

  busyId.value = item.answer_id
  try {
    const result = await api.gradeAnswer(item.answer_id, {
      score,
      comment: draft.comment.trim() || null,
    })
    data.value.items = data.value.items.filter((record) => record.answer_id !== item.answer_id)
    data.value.total -= 1
    delete drafts[item.answer_id]
    // 整卷作答会回写整卷成绩，提示里带上重算后的分数
    const paperTip =
      result.paper_score === null || result.paper_score === undefined
        ? ''
        : `，该卷当前 ${result.paper_score} 分`
    showNotice(`已批改：${item.question_code} 得 ${result.score} 分${paperTip}`)
    await Promise.all([loadSummary(), loadHistory(1)])
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    busyId.value = null
  }
}

function formatTime(value: string): string {
  return value.replace('T', ' ').slice(0, 16)
}

function openImage(url: string) {
  window.open(url, '_blank', 'noopener')
}

// 得分率按 0—1 返回，展示时换算成百分比
function rateText(rate: number | null | undefined): string {
  if (rate === null || rate === undefined) return '—'
  return `${Math.round(rate * 100)}%`
}

onMounted(async () => {
  await Promise.all([load(1), loadSummary()])
})
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">教师批改</h1>
        <p class="page-subtitle">
          学生提交的解答题在这里排队，教师对照参考答案与解析给分并写评语；得分率不足 60% 自动收录进该学生的错题本
        </p>
        <p class="muted small">演示环境：暂不区分教师角色，所有登录用户均可批改</p>
      </div>
      <RouterLink class="btn" to="/grading/students">学生成绩</RouterLink>
    </div>

    <section class="stat-grid">
      <article class="stat-card card">
        <span class="stat-label">待批改</span>
        <strong class="stat-value">{{ summary ? summary.pending_total : '—' }}</strong>
      </article>
      <article class="stat-card card">
        <span class="stat-label">已批改</span>
        <strong class="stat-value">{{ summary ? summary.reviewed_total : '—' }}</strong>
      </article>
      <article class="stat-card card">
        <span class="stat-label">今日批改</span>
        <strong class="stat-value">{{ summary ? summary.reviewed_today : '—' }}</strong>
      </article>
      <article class="stat-card card">
        <span class="stat-label">整卷待批改</span>
        <strong class="stat-value">{{ summary ? summary.exam_pending : '—' }}</strong>
      </article>
      <article class="stat-card card">
        <span class="stat-label">平均得分率</span>
        <strong class="stat-value">{{ rateText(summary?.average_score_rate) }}</strong>
      </article>
    </section>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <div class="tabs">
      <button
        type="button"
        class="tab"
        :class="{ active: tab === 'pending' }"
        @click="switchTab('pending')"
      >
        待批改<span v-if="summary" class="tab-count">{{ summary.pending_total }}</span>
      </button>
      <button
        type="button"
        class="tab"
        :class="{ active: tab === 'history' }"
        @click="switchTab('history')"
      >
        批改历史<span v-if="summary" class="tab-count">{{ summary.reviewed_total }}</span>
      </button>
    </div>

    <div class="filter-bar card">
      <div class="field type-field">
        <label class="field-label">题型</label>
        <select v-model.number="typeFilter" class="select" @change="applyFilter">
          <option v-for="option in TYPE_OPTIONS" :key="option.value" :value="option.value">
            {{ option.label }}
          </option>
        </select>
      </div>
      <div class="field keyword-field">
        <label class="field-label">关键字</label>
        <input
          v-model="keywordInput"
          class="input"
          type="text"
          placeholder="题号或题干片段，回车查询"
          @keyup.enter="applyFilter"
        />
      </div>
      <button class="btn btn-primary btn-sm" type="button" @click="applyFilter">查询</button>
      <button class="btn btn-ghost btn-sm" type="button" @click="resetFilter">重置</button>
      <span v-if="keyword" class="muted small">当前关键字：{{ keyword }}</span>
    </div>

    <p v-if="paperFilter" class="paper-filter">
      当前筛选：试卷 {{ paperFilter }}
      <button class="link-btn" type="button" @click="clearPaperFilter">清除</button>
    </p>

    <template v-if="tab === 'pending'">
      <p v-if="error" class="empty">加载失败：{{ error }}</p>
      <p v-else-if="loading" class="loading">正在加载待批改作答…</p>

      <template v-else-if="data.items.length">
        <div class="grade-list">
          <article v-for="item in data.items" :key="item.answer_id" class="grade-card card">
            <div class="row wrap gap-8">
              <span class="chip chip-accent">{{ item.type_label }}</span>
              <span class="chip">{{ item.question_code }}</span>
              <span class="chip">{{ item.source }}{{ item.paper_title ? ` · ${item.paper_title}` : '' }}</span>
              <span class="chip">满分 {{ item.max_score }} 分</span>
              <span class="spacer" />
              <span class="muted small">{{ item.student_name }}</span>
              <span class="muted small">{{ formatTime(item.created_at) }}</span>
            </div>

            <RouterLink class="grade-stem" :to="`/questions/${item.question_id}`">
              <MathText :text="item.stem" />
            </RouterLink>

            <div v-if="item.figure_urls.length" class="grade-figures">
              <figure v-for="(url, index) in item.figure_urls" :key="url" class="figure">
                <img :src="url" :alt="`题目配图 ${index + 1}`" loading="lazy" />
              </figure>
            </div>

            <section class="answer-block">
              <h3 class="mini-title">学生作答</h3>
              <p v-if="item.user_answer" class="answer-text"><MathText :text="item.user_answer" /></p>
              <p v-else class="muted small">学生未填写作答内容</p>
              <ul v-if="item.image_urls.length" class="answer-thumbs">
                <li v-for="(url, index) in item.image_urls" :key="url">
                  <img
                    :src="url"
                    :alt="`作答图片 ${index + 1}`"
                    loading="lazy"
                    @click="openImage(url)"
                  />
                </li>
              </ul>
            </section>

            <section class="ref-block">
              <button
                class="ai-toggle"
                type="button"
                @click="answerOpen[item.answer_id] = !answerOpen[item.answer_id]"
              >
                {{ answerOpen[item.answer_id] ? '收起' : '展开' }} 参考答案
              </button>
              <div v-if="answerOpen[item.answer_id]" class="ref-content">
                <p class="ref-answer"><MathText :text="item.standard_answer || '暂无参考答案'" /></p>
              </div>

              <template v-if="item.analysis">
                <button
                  class="ai-toggle analysis-toggle"
                  type="button"
                  @click="analysisOpen[item.answer_id] = !analysisOpen[item.answer_id]"
                >
                  {{ analysisOpen[item.answer_id] ? '收起' : '展开' }} 解析
                </button>
                <div v-if="analysisOpen[item.answer_id]" class="ref-content">
                  <p class="ref-analysis"><MathText :text="item.analysis" /></p>
                </div>
              </template>
            </section>

            <section v-if="item.ai_suggestion" class="ai-block">
              <button class="ai-toggle" type="button" @click="aiOpen[item.answer_id] = !aiOpen[item.answer_id]">
                {{ aiOpen[item.answer_id] ? '收起' : '展开' }} AI 批改建议
              </button>
              <div v-if="aiOpen[item.answer_id]" class="ai-content">
                <MathText :text="item.ai_suggestion" />
              </div>
            </section>

            <div class="grade-form">
              <div class="field score-field">
                <label class="field-label">分数</label>
                <input
                  v-model="draftOf(item).score"
                  class="input"
                  type="number"
                  min="0"
                  :max="item.max_score"
                  step="0.5"
                  :placeholder="`0—${item.max_score}`"
                />
              </div>
              <div class="field comment-field">
                <label class="field-label">评语</label>
                <textarea
                  v-model="draftOf(item).comment"
                  rows="2"
                  placeholder="指出扣分点与改进建议（选填）"
                ></textarea>
              </div>
              <button
                class="btn btn-primary"
                type="button"
                :disabled="busyId === item.answer_id"
                @click="submit(item)"
              >
                {{ busyId === item.answer_id ? '提交中…' : '提交批改' }}
              </button>
            </div>
          </article>
        </div>

        <nav v-if="totalPages > 1" class="pager">
          <button class="btn btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
          <span class="muted small">{{ page }} / {{ totalPages }}</span>
          <button class="btn btn-sm" :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
        </nav>
      </template>

      <p v-else class="empty empty-card card">
        暂无可批改的解答题。需要学生先在题目详情页提交解答题作答（含自评），作答才会进入待批改队列。
      </p>
    </template>

    <template v-else>
      <p v-if="historyError" class="empty">加载失败：{{ historyError }}</p>
      <p v-else-if="historyLoading" class="loading">正在加载批改历史…</p>

      <template v-else-if="history.items.length">
        <div class="card table-card">
          <table class="data-table">
            <thead>
              <tr>
                <th>题号</th>
                <th>来源</th>
                <th>学生</th>
                <th>得分 / 满分</th>
                <th>作答图片</th>
                <th>评语</th>
                <th>批改人</th>
                <th>批改时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in history.items" :key="item.answer_id">
                <td class="code-cell">
                  <RouterLink :to="`/questions/${item.question_id}`">{{ item.question_code }}</RouterLink>
                </td>
                <td class="source-cell">
                  {{ item.source }}
                  <span v-if="item.paper_title" class="muted small">{{ item.paper_title }}</span>
                </td>
                <td>{{ item.student_name }}</td>
                <td class="score-cell">
                  <strong>{{ item.score }}</strong> / {{ item.max_score }}
                </td>
                <td>
                  <ul v-if="item.image_urls.length" class="answer-thumbs">
                    <li v-for="(url, index) in item.image_urls" :key="url">
                      <img
                        :src="url"
                        :alt="`作答图片 ${index + 1}`"
                        loading="lazy"
                        @click="openImage(url)"
                      />
                    </li>
                  </ul>
                  <span v-else class="muted">—</span>
                </td>
                <td class="comment-cell">{{ item.comment || '—' }}</td>
                <td>{{ item.grader_name }}</td>
                <td class="muted">{{ formatTime(item.reviewed_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>

        <nav v-if="historyPages > 1" class="pager">
          <button class="btn btn-sm" :disabled="historyPage <= 1" @click="goHistoryPage(historyPage - 1)">
            上一页
          </button>
          <span class="muted small">{{ historyPage }} / {{ historyPages }}</span>
          <button
            class="btn btn-sm"
            :disabled="historyPage >= historyPages"
            @click="goHistoryPage(historyPage + 1)"
          >
            下一页
          </button>
        </nav>
      </template>

      <p v-else class="empty empty-card card">还没有批改记录。</p>
    </template>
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
  grid-template-columns: repeat(auto-fit, minmax(160px, 1fr));
  gap: 12px;
  margin-bottom: 16px;
}

.stat-card {
  display: flex;
  flex-direction: column;
  gap: 2px;
  padding: 14px 18px;
}

.stat-label {
  font-size: 13px;
  color: var(--c-muted);
  letter-spacing: 0.04em;
}

.stat-value {
  font-family: var(--font-serif);
  font-size: 26px;
  line-height: 1.35;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.tabs {
  display: flex;
  gap: 6px;
  border-bottom: 1px solid var(--c-line);
  margin-bottom: 14px;
}

.tab {
  border: none;
  background: transparent;
  padding: 10px 16px;
  font-size: 14px;
  color: var(--c-muted);
  border-bottom: 2px solid transparent;
  margin-bottom: -1px;
}

.tab:hover {
  color: var(--c-ink);
}

.tab.active {
  color: var(--c-primary);
  border-bottom-color: var(--c-primary);
  font-weight: 600;
}

.tab-count {
  margin-left: 6px;
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  color: var(--c-muted);
}

.tab.active .tab-count {
  color: var(--c-primary);
}

.filter-bar {
  display: flex;
  align-items: flex-end;
  flex-wrap: wrap;
  gap: 10px;
  padding: 12px 16px;
  margin-bottom: 14px;
}

.type-field {
  width: 150px;
}

/* 按试卷筛选的提示条：从班级作业「去批改」跳转过来时显示 */
.paper-filter {
  display: flex;
  align-items: center;
  gap: 8px;
  margin: -6px 0 14px;
  padding: 8px 14px;
  border-radius: var(--radius-md);
  border: 1px solid #dce6f2;
  background: #f4f8fd;
  color: var(--c-primary);
  font-size: 13px;
}

.link-btn {
  border: none;
  background: transparent;
  padding: 0;
  font-size: 13px;
  color: var(--c-primary);
  text-decoration: underline;
}

.source-cell {
  white-space: nowrap;
  font-size: 13px;
}

.source-cell .muted {
  margin-left: 6px;
}

.keyword-field {
  flex: 1;
  min-width: 200px;
}

.grade-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.grade-card {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.grade-stem {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: 15px;
  line-height: 1.8;
}

.grade-stem:hover {
  color: var(--c-primary);
}

.grade-figures {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.figure {
  margin: 0;
  padding: 8px;
  border: 1px solid var(--c-line);
  border-radius: 8px;
  background: #fff;
}

.figure img {
  max-width: 100%;
  max-height: 220px;
  height: auto;
}

.mini-title {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
  margin-bottom: 6px;
}

.answer-block,
.ai-block,
.ref-block {
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: #f7f9fb;
  border: 1px solid var(--c-line);
}

.ref-block {
  background: #fbfaf6;
  border-color: #eee5d6;
}

.answer-text {
  font-size: 14px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}

/* 学生上传的作答图片：缩略图，点击新窗口看原图 */
.answer-thumbs {
  list-style: none;
  margin: 10px 0 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.answer-thumbs li {
  width: 72px;
  height: 72px;
  border: 1px solid var(--c-line);
  border-radius: 6px;
  overflow: hidden;
  background: #fff;
}

.answer-thumbs img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  cursor: zoom-in;
}

.ai-toggle {
  border: none;
  background: transparent;
  padding: 0;
  font-size: 13px;
  color: var(--c-primary);
}

.ai-toggle:hover {
  text-decoration: underline;
}

.analysis-toggle {
  margin-top: 8px;
  display: block;
}

.ai-content {
  margin-top: 8px;
  font-size: 13.5px;
  line-height: 1.8;
  color: var(--c-ink-soft);
}

.ref-content {
  margin-top: 8px;
  font-size: 14px;
  line-height: 1.9;
  color: var(--c-ink-soft);
}

.ref-answer {
  color: var(--c-green);
  font-weight: 600;
}

.ref-analysis {
  white-space: pre-wrap;
  word-break: break-word;
}

.grade-form {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
}

.score-field {
  width: 110px;
}

.comment-field {
  flex: 1;
  min-width: 220px;
}

.comment-field textarea {
  width: 100%;
  padding: 9px 12px;
  border: 1px solid var(--c-line-strong);
  border-radius: var(--radius-md);
  background: var(--c-surface);
  font-size: 14px;
  outline: none;
  resize: vertical;
}

.comment-field textarea:focus {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(31, 78, 121, 0.12);
}

.table-card {
  overflow-x: auto;
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13.5px;
}

.data-table th,
.data-table td {
  padding: 11px 16px;
  border-bottom: 1px solid var(--c-line);
  text-align: left;
  vertical-align: middle;
}

.data-table th {
  color: var(--c-muted);
  font-weight: 500;
  white-space: nowrap;
}

.data-table tr:last-child td {
  border-bottom: none;
}

.code-cell {
  font-family: var(--font-mono);
  font-size: 12.5px;
  white-space: nowrap;
}

.code-cell a {
  color: var(--c-primary);
}

.score-cell {
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}

.score-cell strong {
  color: var(--c-green);
}

.comment-cell {
  min-width: 200px;
  line-height: 1.7;
  color: var(--c-ink-soft);
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-top: 22px;
}

.empty-card {
  padding: 56px 24px;
}
</style>
