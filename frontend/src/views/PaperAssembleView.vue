<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import type { AssembleDraft, AssembleRequest, QuestionFilters } from '../api/types'
import MathText from '../components/MathText.vue'
import { DIFFICULTIES, ORIGINS, STAGES } from '../constants'

const router = useRouter()

const filters = ref<QuestionFilters | null>(null)
const draft = ref<AssembleDraft | null>(null)
const loading = ref(false)
const saving = ref(false)
const error = ref('')

const form = reactive({
  title: '高三数学专项训练卷',
  subtitle: '按考点、来源与难度自动组卷',
  stage: '一轮',
  duration: 45,
  origins: ['真题', '母题'] as string[],
  year_from: '' as number | '',
  year_to: '' as number | '',
  paper: '',
  kp_id: '' as number | '',
  difficulty_min: '' as number | '',
  difficulty_max: '' as number | '',
  counts: { 1: 5, 2: 0, 3: 1, 4: 3 } as Record<number, number>,
  scores: { 1: 5, 2: 5, 3: 5, 4: 12 } as Record<number, number>,
})

const TYPE_ROWS = [
  { value: 1, label: '单选题' },
  { value: 2, label: '多选题' },
  { value: 3, label: '填空题' },
  { value: 4, label: '解答题' },
]

const totalPlanned = computed(() =>
  TYPE_ROWS.reduce((sum, row) => sum + (form.counts[row.value] || 0), 0),
)
const plannedScore = computed(() =>
  TYPE_ROWS.reduce((sum, row) => sum + (form.counts[row.value] || 0) * (form.scores[row.value] || 0), 0),
)

const draftItems = computed(() => {
  if (!draft.value) return []
  return draft.value.sections.flatMap((section) =>
    section.questions.map((question) => ({ question, score: section.score_per_question })),
  )
})

function toggleOrigin(origin: string) {
  const index = form.origins.indexOf(origin)
  if (index >= 0) form.origins.splice(index, 1)
  else form.origins.push(origin)
}

function buildPayload(): AssembleRequest {
  const sections = TYPE_ROWS.filter((row) => (form.counts[row.value] || 0) > 0).map((row) => ({
    question_type: row.value,
    count: form.counts[row.value],
    score_per_question: form.scores[row.value],
  }))
  return {
    title: form.title.trim() || '高三数学专项训练卷',
    subtitle: form.subtitle.trim() || null,
    stage: form.stage || null,
    duration: form.duration ? Number(form.duration) : null,
    origins: form.origins,
    year_from: form.year_from === '' ? null : form.year_from,
    year_to: form.year_to === '' ? null : form.year_to,
    paper: form.paper || null,
    kp_ids: form.kp_id === '' ? [] : [form.kp_id],
    difficulty_min: form.difficulty_min === '' ? null : form.difficulty_min,
    difficulty_max: form.difficulty_max === '' ? null : form.difficulty_max,
    sections,
  }
}

async function preview() {
  error.value = ''
  if (totalPlanned.value === 0) {
    error.value = '请至少为一个题型设置题量'
    return
  }
  loading.value = true
  try {
    draft.value = await api.previewAssemble(buildPayload())
    if (!draft.value.question_count) error.value = '当前筛选条件下没有可用题目，请放宽条件'
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!draft.value || !draft.value.question_count) return
  saving.value = true
  error.value = ''
  try {
    const paper = await api.savePaper({
      title: form.title.trim() || draft.value.title,
      subtitle: form.subtitle.trim() || null,
      stage: form.stage || null,
      duration: form.duration ? Number(form.duration) : null,
      items: draftItems.value.map((entry) => ({ question_id: entry.question.id, score: entry.score })),
      config: draft.value.config,
    })
    router.push(`/papers/custom/${paper.id}`)
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  try {
    filters.value = await api.getFilters()
  } catch {
    filters.value = null
  }
})
</script>

<template>
  <div class="container page">
    <nav class="breadcrumb small">
      <RouterLink to="/papers">真题卷库</RouterLink>
      <span class="sep">/</span>
      <span>智能组卷</span>
    </nav>

    <div class="page-head">
      <div>
        <h1 class="page-title">智能组卷</h1>
        <p class="page-subtitle">按题型分段设置题量与分值，结合考点、来源、年份与难度自动抽题，保存后可直接导出 PDF</p>
      </div>
      <span class="muted small">计划 {{ totalPlanned }} 题 · {{ plannedScore }} 分</span>
    </div>

    <p v-if="error" class="error-box">{{ error }}</p>

    <div class="assemble-layout">
      <aside class="rule-panel card">
        <div class="filter-group field">
          <label class="field-label" for="paper-title">试卷标题</label>
          <input id="paper-title" v-model="form.title" class="input" />
        </div>

        <div class="filter-group field">
          <label class="field-label" for="paper-subtitle">副标题</label>
          <input id="paper-subtitle" v-model="form.subtitle" class="input" placeholder="如：集合与函数专项" />
        </div>

        <div class="inline-fields">
          <div class="field">
            <label class="field-label" for="paper-stage">复习阶段</label>
            <select id="paper-stage" v-model="form.stage" class="select">
              <option value="">不限</option>
              <option v-for="stage in STAGES" :key="stage" :value="stage">{{ stage }}</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="paper-duration">时长（分钟）</label>
            <input id="paper-duration" v-model.number="form.duration" class="input" type="number" min="10" max="180" />
          </div>
        </div>

        <div class="filter-group">
          <span class="field-label">题目来源</span>
          <div class="chip-row">
            <button
              v-for="origin in ORIGINS"
              :key="origin"
              type="button"
              class="chip chip-filter"
              :class="{ 'chip-active': form.origins.includes(origin) }"
              @click="toggleOrigin(origin)"
            >
              {{ origin }}
            </button>
          </div>
        </div>

        <div class="inline-fields">
          <div class="field">
            <label class="field-label" for="year-from">起始年份</label>
            <select id="year-from" v-model="form.year_from" class="select">
              <option value="">不限</option>
              <option v-for="year in filters?.years ?? []" :key="year" :value="year">{{ year }}</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="year-to">截止年份</label>
            <select id="year-to" v-model="form.year_to" class="select">
              <option value="">不限</option>
              <option v-for="year in filters?.years ?? []" :key="year" :value="year">{{ year }}</option>
            </select>
          </div>
        </div>

        <div class="field">
          <label class="field-label" for="paper-source">卷别</label>
          <select id="paper-source" v-model="form.paper" class="select">
            <option value="">不限</option>
            <option v-for="paper in filters?.papers ?? []" :key="paper" :value="paper">{{ paper }}</option>
          </select>
        </div>

        <div class="field">
          <label class="field-label" for="paper-kp">考点 / 题型</label>
          <select id="paper-kp" v-model="form.kp_id" class="select">
            <option value="">不限</option>
            <option v-for="kp in filters?.knowledge_points ?? []" :key="kp.id" :value="kp.id">{{ kp.name }}</option>
          </select>
        </div>

        <div class="inline-fields">
          <div class="field">
            <label class="field-label" for="dif-min">最低难度</label>
            <select id="dif-min" v-model="form.difficulty_min" class="select">
              <option value="">不限</option>
              <option v-for="item in DIFFICULTIES" :key="item.value" :value="item.value">{{ item.label }}</option>
            </select>
          </div>
          <div class="field">
            <label class="field-label" for="dif-max">最高难度</label>
            <select id="dif-max" v-model="form.difficulty_max" class="select">
              <option value="">不限</option>
              <option v-for="item in DIFFICULTIES" :key="item.value" :value="item.value">{{ item.label }}</option>
            </select>
          </div>
        </div>

        <div class="filter-group">
          <span class="field-label">题型与题量</span>
          <div class="type-rows">
            <div v-for="row in TYPE_ROWS" :key="row.value" class="type-row">
              <span class="type-name">{{ row.label }}</span>
              <input v-model.number="form.counts[row.value]" class="input tiny" type="number" min="0" max="30" />
              <span class="type-unit">题 ×</span>
              <input v-model.number="form.scores[row.value]" class="input tiny" type="number" min="1" max="30" />
              <span class="type-unit">分</span>
            </div>
          </div>
        </div>

        <button class="btn btn-primary block" :disabled="loading" @click="preview">
          {{ loading ? '正在抽题…' : '预览抽题结果' }}
        </button>
        <p class="hint small muted">抽题为随机抽样，同一规则多次预览结果可能不同；保存后会固定当前题目。</p>
      </aside>

      <section class="preview-panel">
        <div v-if="!draft" class="empty card empty-panel">
          设置左侧规则后点击“预览抽题结果”，预览满意再保存试卷。
        </div>

        <template v-else>
          <div class="card card-pad preview-head">
            <div>
              <h2 class="preview-title">{{ form.title || draft.title }}</h2>
              <p class="muted small">
                共 {{ draft.question_count }} 题 · 满分 {{ draft.total_score }} 分
                <span v-if="draft.duration"> · 建议 {{ draft.duration }} 分钟</span>
              </p>
            </div>
            <div class="row gap-8">
              <button class="btn" :disabled="loading" @click="preview">重新抽题</button>
              <button class="btn btn-primary" :disabled="saving || !draft.question_count" @click="save">
                {{ saving ? '保存中…' : '保存试卷' }}
              </button>
            </div>
          </div>

          <ul v-if="draft.warnings.length" class="warnings">
            <li v-for="warning in draft.warnings" :key="warning">{{ warning }}</li>
          </ul>

          <div v-for="(section, sectionIndex) in draft.sections" :key="section.question_type" class="section-block card">
            <div class="section-bar">
              <strong>{{ section.type_label }}</strong>
              <span class="muted small">
                {{ section.questions.length }} 题 · 每题 {{ section.score_per_question }} 分
              </span>
            </div>
            <ol class="preview-list">
              <li v-for="(question, index) in section.questions" :key="question.id" class="preview-item">
                <span class="item-no">
                  {{ draft.sections.slice(0, sectionIndex).reduce((sum, item) => sum + item.questions.length, 0) + index + 1 }}
                </span>
                <div class="item-body">
                  <div class="row wrap gap-6">
                    <span class="chip">{{ question.origin }}</span>
                    <span class="chip">{{ question.difficulty_label }}</span>
                    <span v-if="question.primary_kp" class="chip chip-primary">{{ question.primary_kp.name }}</span>
                    <span class="muted small">{{ question.code }}</span>
                  </div>
                  <p class="item-stem"><MathText :text="question.stem" /></p>
                </div>
              </li>
            </ol>
          </div>
        </template>
      </section>
    </div>
  </div>
</template>

<style scoped>
.breadcrumb {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--c-muted);
  margin-bottom: 14px;
}

.breadcrumb a:hover {
  color: var(--c-primary);
  text-decoration: underline;
}

.sep {
  color: var(--c-line-strong);
}

.error-box {
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: var(--c-red-soft);
  color: var(--c-red);
  font-size: 13px;
  margin-bottom: 14px;
}

.assemble-layout {
  display: grid;
  grid-template-columns: 340px minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}

.rule-panel {
  padding: 20px;
  display: flex;
  flex-direction: column;
  gap: 16px;
  position: sticky;
  top: 88px;
}

.filter-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.inline-fields {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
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

.type-rows {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.type-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.type-name {
  width: 64px;
  font-size: 13px;
  color: var(--c-ink-soft);
}

.input.tiny {
  width: 58px;
  padding: 6px 8px;
  text-align: center;
}

.type-unit {
  font-size: 12px;
  color: var(--c-muted);
}

.block {
  width: 100%;
}

.hint {
  line-height: 1.7;
}

.preview-panel {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.empty-panel {
  padding: 60px 24px;
}

.preview-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.preview-title {
  font-size: 20px;
  margin-bottom: 4px;
}

.warnings {
  list-style: none;
  padding: 12px 16px;
  border-radius: var(--radius-md);
  background: var(--c-accent-soft);
  color: var(--c-accent);
  font-size: 13px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.section-block {
  overflow: hidden;
}

.section-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 18px;
  background: #fafbfc;
  border-bottom: 1px solid var(--c-line);
}

.preview-list {
  padding: 6px 18px 14px;
}

.preview-item {
  display: flex;
  gap: 12px;
  padding: 12px 0;
  border-bottom: 1px dashed var(--c-line);
}

.preview-item:last-child {
  border-bottom: none;
}

.item-no {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--c-primary);
  padding-top: 2px;
  min-width: 22px;
}

.item-body {
  flex: 1;
  min-width: 0;
}

.item-stem {
  margin-top: 6px;
  font-size: 14px;
  line-height: 1.8;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

@media (max-width: 960px) {
  .assemble-layout {
    grid-template-columns: 1fr;
  }

  .rule-panel {
    position: static;
  }
}
</style>
