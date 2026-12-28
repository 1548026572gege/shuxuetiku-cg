<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, type QuestionQueryParams } from '../api'
import type { PageResult, QuestionBrief, QuestionFilters, SchoolSummary } from '../api/types'
import QuestionCard from '../components/QuestionCard.vue'
import { DIFFICULTIES, ORIGINS, QUESTION_TYPES, STAGES } from '../constants'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const pageSize = 10
const result = ref<PageResult<QuestionBrief>>({ items: [], total: 0, page: 1, page_size: pageSize })
const filters = ref<QuestionFilters | null>(null)
const loading = ref(false)
const error = ref('')
const page = ref(1)
// 我加入/创建的学校：登录且至少有一所时才在题卡上显示「加入校本库」
const schools = ref<SchoolSummary[]>([])
const notice = ref('')
const noticeError = ref(false)

const form = reactive({
  keyword: '',
  origin: '',
  year: '' as number | '',
  paper: '',
  difficulty: '' as number | '',
  question_type: '' as number | '',
  stage: '',
  kp_id: '' as number | '',
  // 范围：all 全部可见 / public 仅公共 / school 仅校本
  scope: 'all',
  sort: 'latest',
})

const totalPages = computed(() => Math.max(1, Math.ceil(result.value.total / pageSize)))

// 筛选方案保存在本地浏览器，跨页面/重启仍可复用
interface FilterPreset {
  id: number
  name: string
  query: Record<string, string>
}

const PRESET_KEY = 'shuxuetiku.filter-presets'
const presets = ref<FilterPreset[]>(JSON.parse(localStorage.getItem(PRESET_KEY) ?? '[]'))

function persistPresets() {
  localStorage.setItem(PRESET_KEY, JSON.stringify(presets.value))
}

function savePreset() {
  const query = { ...(route.query as Record<string, string>) }
  delete query.page
  if (!Object.keys(query).length) {
    window.alert('请先设置筛选条件再保存')
    return
  }
  const name = window.prompt('筛选方案名称', form.keyword || '未命名方案')
  if (!name?.trim()) return
  presets.value = [
    ...presets.value.filter((preset) => preset.name !== name.trim()),
    { id: Date.now(), name: name.trim(), query },
  ]
  persistPresets()
}

function applyPreset(preset: FilterPreset) {
  router.replace({ query: { ...preset.query } })
}

function removePreset(id: number) {
  presets.value = presets.value.filter((preset) => preset.id !== id)
  persistPresets()
}

const visiblePages = computed(() => {
  const total = totalPages.value
  const current = page.value
  const start = Math.max(1, Math.min(current - 2, total - 4))
  const end = Math.min(total, start + 4)
  const pages: number[] = []
  for (let index = start; index <= end; index += 1) pages.push(index)
  return pages
})

function readQuery() {
  const query = route.query
  form.keyword = (query.keyword as string) ?? ''
  form.origin = (query.origin as string) ?? ''
  form.year = query.year ? Number(query.year) : ''
  form.paper = (query.paper as string) ?? ''
  form.difficulty = query.difficulty ? Number(query.difficulty) : ''
  form.question_type = query.question_type ? Number(query.question_type) : ''
  form.stage = (query.stage as string) ?? ''
  form.kp_id = query.kp_id ? Number(query.kp_id) : ''
  form.scope = (query.scope as string) ?? 'all'
  form.sort = (query.sort as string) ?? 'latest'
  page.value = query.page ? Number(query.page) : 1
}

function buildParams(): QuestionQueryParams {
  const params: QuestionQueryParams = { page: page.value, page_size: pageSize, sort: form.sort }
  if (form.keyword.trim()) params.keyword = form.keyword.trim()
  if (form.origin) params.origin = form.origin
  if (form.year !== '') params.year = form.year
  if (form.paper) params.paper = form.paper
  if (form.difficulty !== '') params.difficulty = form.difficulty
  if (form.question_type !== '') params.question_type = form.question_type
  if (form.stage) params.stage = form.stage
  if (form.kp_id !== '') params.kp_id = form.kp_id
  if (form.scope !== 'all') params.scope = form.scope as 'public' | 'school'
  return params
}

async function fetchQuestions() {
  loading.value = true
  error.value = ''
  try {
    result.value = await api.listQuestions(buildParams())
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

function applyFilters() {
  const query: Record<string, string> = {}
  if (form.keyword.trim()) query.keyword = form.keyword.trim()
  if (form.origin) query.origin = form.origin
  if (form.year !== '') query.year = String(form.year)
  if (form.paper) query.paper = form.paper
  if (form.difficulty !== '') query.difficulty = String(form.difficulty)
  if (form.question_type !== '') query.question_type = String(form.question_type)
  if (form.stage) query.stage = form.stage
  if (form.kp_id !== '') query.kp_id = String(form.kp_id)
  if (form.scope !== 'all') query.scope = form.scope
  if (form.sort !== 'latest') query.sort = form.sort
  query.page = '1'
  router.replace({ query })
}

function resetFilters() {
  router.replace({ query: {} })
}

function toggleOrigin(origin: string) {
  form.origin = form.origin === origin ? '' : origin
  applyFilters()
}

function toggleDifficulty(value: number) {
  form.difficulty = form.difficulty === value ? '' : value
  applyFilters()
}

function toggleStage(stage: string) {
  form.stage = form.stage === stage ? '' : stage
  applyFilters()
}

function goPage(target: number) {
  if (target < 1 || target > totalPages.value) return
  router.replace({ query: { ...route.query, page: String(target) } })
}

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

// 批量入口：把单题复制到我所在的学校（校本题库），结果在筛选区上方提示
async function addToSchool(question: QuestionBrief, event: Event) {
  const select = event.target as HTMLSelectElement
  const schoolId = Number(select.value)
  select.value = ''
  if (!schoolId) return
  const school = schools.value.find((item) => item.id === schoolId)
  try {
    const result = await api.importToSchool(schoolId, [question.id])
    if (result.imported) {
      showNotice(`已加入「${school?.name ?? '本校'}」：${question.code}`)
    } else {
      showNotice(
        `未加入「${school?.name ?? '本校'}」：${result.skipped_reasons[0]?.reason ?? '已存在'}`,
        true,
      )
    }
  } catch (err) {
    showNotice((err as Error).message, true)
  }
}

watch(
  () => route.query,
  async () => {
    readQuery()
    await fetchQuestions()
  },
  { immediate: true },
)

onMounted(async () => {
  try {
    filters.value = await api.getFilters()
  } catch {
    filters.value = null
  }
  // 登录后取我所在的学校，供题卡上的「加入校本库」使用
  if (auth.isLoggedIn) {
    try {
      schools.value = await api.getSchools()
    } catch {
      schools.value = []
    }
  }
})
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">题库检索</h1>
        <p class="page-subtitle">按年份、卷别、考点、难度与阶段组合筛选，支持题干、解析与题号关键词搜索</p>
      </div>
      <span class="muted small">共 {{ result.total }} 道题</span>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <div class="search-bar card">
      <form class="search-form" @submit.prevent="applyFilters">
        <input v-model="form.keyword" class="input search-input" placeholder="搜索题干、考点、方法或题号，如：集合、裂项、2022-新高考Ⅰ卷-01；支持 \frac、sin 等公式符号" />
        <select v-model="form.sort" class="select sort-select" @change="applyFilters">
          <option value="latest">按年份最新</option>
          <option value="year_asc">按年份最早</option>
          <option value="difficulty_asc">难度由易到难</option>
          <option value="difficulty_desc">难度由难到易</option>
        </select>
        <button type="submit" class="btn btn-primary">检索</button>
      </form>
    </div>

    <div class="browse">
      <aside class="filter-panel card">
        <div class="filter-head">
          <h2 class="filter-title">筛选条件</h2>
          <div class="row gap-8">
            <button class="btn btn-sm btn-ghost" type="button" @click="savePreset">保存筛选</button>
            <button class="btn btn-sm btn-ghost" type="button" @click="resetFilters">重置</button>
          </div>
        </div>

        <div v-if="presets.length" class="filter-group">
          <span class="field-label">我的筛选方案</span>
          <div class="chip-row">
            <span
              v-for="preset in presets"
              :key="preset.id"
              class="chip chip-filter preset-chip"
              @click="applyPreset(preset)"
            >
              {{ preset.name }}
              <button class="preset-del" type="button" title="删除方案" @click.stop="removePreset(preset.id)">×</button>
            </span>
          </div>
        </div>

        <div class="filter-group">
          <span class="field-label">来源类型</span>
          <div class="chip-row">
            <button
              v-for="origin in ORIGINS"
              :key="origin"
              type="button"
              class="chip chip-filter"
              :class="{ 'chip-active': form.origin === origin }"
              @click="toggleOrigin(origin)"
            >
              {{ origin }}
            </button>
          </div>
        </div>

        <div class="filter-group">
          <span class="field-label">难度</span>
          <div class="chip-row">
            <button
              v-for="item in DIFFICULTIES"
              :key="item.value"
              type="button"
              class="chip chip-filter"
              :class="{ 'chip-active': form.difficulty === item.value }"
              @click="toggleDifficulty(item.value)"
            >
              {{ item.label }}
            </button>
          </div>
        </div>

        <div class="filter-group">
          <span class="field-label">复习阶段</span>
          <div class="chip-row">
            <button
              v-for="stage in STAGES"
              :key="stage"
              type="button"
              class="chip chip-filter"
              :class="{ 'chip-active': form.stage === stage }"
              @click="toggleStage(stage)"
            >
              {{ stage }}
            </button>
          </div>
        </div>

        <div class="field filter-group">
          <label class="field-label" for="filter-scope">范围</label>
          <select id="filter-scope" v-model="form.scope" class="select" @change="applyFilters">
            <option value="all">全部可见</option>
            <option value="public">仅公共题</option>
            <option value="school">仅校本题</option>
          </select>
        </div>

        <div class="field filter-group">
          <label class="field-label" for="filter-year">年份</label>
          <select id="filter-year" v-model="form.year" class="select" @change="applyFilters">
            <option value="">全部年份</option>
            <option v-for="year in filters?.years ?? []" :key="year" :value="year">{{ year }} 年</option>
          </select>
        </div>

        <div class="field filter-group">
          <label class="field-label" for="filter-paper">卷别 / 地区</label>
          <select id="filter-paper" v-model="form.paper" class="select" @change="applyFilters">
            <option value="">全部卷别</option>
            <option v-for="paper in filters?.papers ?? []" :key="paper" :value="paper">{{ paper }}</option>
          </select>
        </div>

        <div class="field filter-group">
          <label class="field-label" for="filter-type">题型</label>
          <select id="filter-type" v-model="form.question_type" class="select" @change="applyFilters">
            <option value="">全部题型</option>
            <option v-for="item in QUESTION_TYPES" :key="item.value" :value="item.value">{{ item.label }}</option>
          </select>
        </div>

        <div class="field filter-group">
          <label class="field-label" for="filter-kp">考点 / 题型</label>
          <select id="filter-kp" v-model="form.kp_id" class="select" @change="applyFilters">
            <option value="">全部考点</option>
            <option v-for="kp in filters?.knowledge_points ?? []" :key="kp.id" :value="kp.id">
              {{ kp.name }}
            </option>
          </select>
        </div>
      </aside>

      <section class="results">
        <p v-if="error" class="empty">加载失败：{{ error }}</p>

        <div v-if="loading" class="result-list">
          <div v-for="index in 3" :key="index" class="skeleton skeleton-card"></div>
        </div>

        <template v-else-if="result.items.length">
          <div class="result-list">
            <QuestionCard
              v-for="question in result.items"
              :key="question.id"
              :question="question"
              :keyword="form.keyword"
            >
              <template v-if="schools.length" #actions>
                <select
                  class="select school-select"
                  :value="''"
                  title="把这道题复制到校本库"
                  @change="addToSchool(question, $event)"
                >
                  <option value="" disabled>加入校本库</option>
                  <option v-for="school in schools" :key="school.id" :value="school.id">
                    {{ school.name }}
                  </option>
                </select>
              </template>
            </QuestionCard>
          </div>

          <nav class="pager" v-if="totalPages > 1">
            <button class="btn btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
            <button
              v-for="item in visiblePages"
              :key="item"
              class="btn btn-sm page-btn"
              :class="{ 'btn-primary': item === page }"
              @click="goPage(item)"
            >
              {{ item }}
            </button>
            <button class="btn btn-sm" :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
          </nav>
        </template>

        <p v-else class="empty empty-card card">
          没有符合条件的题目。可以尝试减少筛选条件，或切换来源类型（真题 / 母题 / 变式）。
        </p>
      </section>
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

/* 题卡右上角的「加入校本库」下拉：宽度收窄，不撑开题头 */
.school-select {
  width: 118px;
  flex-shrink: 0;
  padding: 2px 6px;
  font-size: 12px;
  border-radius: var(--radius-sm);
}

.search-bar {
  padding: 14px 16px;
  margin-bottom: 18px;
}

.search-form {
  display: flex;
  gap: 10px;
}

.search-input {
  flex: 1;
}

.sort-select {
  width: 170px;
  flex-shrink: 0;
}

.browse {
  display: grid;
  grid-template-columns: 262px minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}

.filter-panel {
  position: sticky;
  top: 88px;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.filter-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.filter-title {
  font-size: 16px;
}

.filter-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.chip-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.chip-filter {
  cursor: pointer;
  border: 1px solid var(--c-line);
  background: var(--c-surface);
  transition: all 0.16s ease;
}

.chip-filter:hover {
  border-color: var(--c-primary);
  color: var(--c-primary);
}

.chip-active {
  background: var(--c-primary);
  border-color: var(--c-primary);
  color: #fff;
}

.chip-active:hover {
  color: #fff;
}

.result-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.skeleton-card {
  height: 148px;
}

.empty-card {
  padding: 56px 24px;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  margin-top: 22px;
}

.page-btn {
  min-width: 36px;
}

@media (max-width: 900px) {
  .browse {
    grid-template-columns: 1fr;
  }

  .filter-panel {
    position: static;
  }

  .search-form {
    flex-wrap: wrap;
  }

  .sort-select {
    width: 100%;
    order: 3;
  }
}
.preset-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}

.preset-del {
  border: none;
  background: transparent;
  color: inherit;
  cursor: pointer;
  font-size: 13px;
  padding: 0;
  line-height: 1;
}
</style>
