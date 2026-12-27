<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import type { LessonDetail, LessonQuestion, LessonSection } from '../api/types'
import { useAuthStore } from '../stores/auth'
import MathText from '../components/MathText.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const lesson = ref<LessonDetail | null>(null)
const loading = ref(true)
const notFound = ref(false)
const error = ref('')
const message = ref('')

const editing = ref(false)
const saving = ref(false)
const generating = ref(false)
const form = ref({
  objectives: '',
  intro: '',
  summary: '',
  sections: [] as LessonSection[],
  exampleIds: '',
  variantIds: '',
})

const kpId = computed(() => Number(route.params.kpId))

const objectives = computed(
  () => (lesson.value?.objectives ?? '').split('\n').map((line) => line.trim()).filter(Boolean),
)

const statusLabel = computed(() => (lesson.value?.status === 'draft' ? '草稿' : '已发布'))

const updatedText = computed(() => {
  const value = lesson.value?.updated_at
  return value ? value.slice(0, 16).replace('T', ' ') : '—'
})

function idText(ids: number[] | null | undefined): string {
  return (ids ?? []).join(', ')
}

function parseIds(text: string): number[] {
  return text
    .split(/[,，\s]+/)
    .map((item) => Number(item.trim()))
    .filter((value) => Number.isInteger(value) && value > 0)
    .slice(0, 4)
}

function resetForm(detail: LessonDetail) {
  form.value = {
    objectives: detail.objectives ?? '',
    intro: detail.intro ?? '',
    summary: detail.summary ?? '',
    sections: detail.sections.map((section) => ({ ...section })),
    exampleIds: idText(detail.examples.map((item) => item.id)),
    variantIds: idText(detail.variants.map((item) => item.id)),
  }
}

async function load() {
  loading.value = true
  notFound.value = false
  error.value = ''
  try {
    const detail = await api.getLesson(kpId.value)
    lesson.value = detail
    resetForm(detail)
  } catch (err) {
    lesson.value = null
    const text = (err as Error).message
    if (text.includes('暂无课程')) notFound.value = true
    else error.value = text
  } finally {
    loading.value = false
  }
}

function startEdit() {
  if (!auth.isLoggedIn) {
    router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  if (lesson.value) resetForm(lesson.value)
  editing.value = true
  message.value = ''
  error.value = ''
}

async function save() {
  saving.value = true
  error.value = ''
  message.value = ''
  try {
    const result = await api.saveLesson(kpId.value, {
      objectives: form.value.objectives,
      intro: form.value.intro,
      summary: form.value.summary,
      sections: form.value.sections,
      example_ids: parseIds(form.value.exampleIds),
      variant_ids: parseIds(form.value.variantIds),
    })
    lesson.value = result
    resetForm(result)
    editing.value = false
    message.value = result.skipped_ids.length
      ? `课程已保存；以下题号不存在已剔除：${result.skipped_ids.join(', ')}`
      : '课程已保存'
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    saving.value = false
  }
}

async function regenerate() {
  if (!auth.isLoggedIn) {
    router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  if (!window.confirm('重新生成会覆盖当前课程内容，是否继续？')) return
  generating.value = true
  error.value = ''
  message.value = ''
  try {
    const detail = await api.generateLesson(kpId.value, true)
    lesson.value = detail
    resetForm(detail)
    editing.value = false
    message.value = '已重新生成初稿'
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    generating.value = false
  }
}

async function createLesson() {
  if (!auth.isLoggedIn) {
    router.push({ name: 'login', query: { redirect: route.fullPath } })
    return
  }
  generating.value = true
  try {
    const detail = await api.generateLesson(kpId.value)
    lesson.value = detail
    resetForm(detail)
    notFound.value = false
    message.value = '已生成课程初稿'
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    generating.value = false
  }
}

function figureStem(question: LessonQuestion): string {
  return question.figure_urls.length
    ? question.stem.replace(/\s*（配图见原卷）\s*$/, '')
    : question.stem
}

watch(kpId, load)
onMounted(load)
</script>

<template>
  <div class="container page">
    <p v-if="loading" class="loading">正在加载课程…</p>
    <p v-else-if="error && !lesson" class="empty">加载失败：{{ error }}</p>

    <div v-else-if="notFound" class="card card-pad missing">
      <h1 class="page-title">该考点暂无课程</h1>
      <p class="muted">可以先生成一份初稿（需登录），再按需编辑学习目标、分节讲解与例题。</p>
      <div class="row wrap gap-8">
        <button class="btn btn-primary" type="button" :disabled="generating" @click="createLesson">
          {{ generating ? '生成中…' : '生成初稿' }}
        </button>
        <RouterLink class="btn" to="/lessons">返回专题课程</RouterLink>
      </div>
    </div>

    <template v-else-if="lesson">
      <header class="lesson-head card card-pad">
        <div class="row wrap gap-8">
          <RouterLink class="chip chip-primary" to="/lessons">专题课程</RouterLink>
          <span class="chip">{{ lesson.module_name }} / {{ lesson.chapter_name }}</span>
          <span v-if="lesson.exam_frequency" class="chip chip-accent">{{ lesson.exam_frequency }}频</span>
          <span class="chip">{{ lesson.practice_count }} 题</span>
          <span class="chip" :class="lesson.status === 'draft' ? '' : 'chip-green'">{{ statusLabel }}</span>
          <span class="spacer" />
          <span class="muted small">更新 {{ updatedText }}</span>
        </div>
        <h1 class="page-title lesson-title">{{ lesson.kp_name }}</h1>

        <div v-if="objectives.length" class="objectives">
          <h2 class="block-title">学习目标</h2>
          <ul>
            <li v-for="(line, index) in objectives" :key="index">
              <MathText :text="line" />
            </li>
          </ul>
        </div>

        <div class="row wrap gap-8 head-actions">
          <button class="btn btn-sm" type="button" @click="startEdit">编辑课程</button>
          <button class="btn btn-sm" type="button" :disabled="generating" @click="regenerate">
            {{ generating ? '生成中…' : '重新生成初稿' }}
          </button>
        </div>
      </header>

      <p v-if="message" class="notice chip-green">{{ message }}</p>
      <p v-if="error" class="notice chip-red">{{ error }}</p>

      <section v-if="editing" class="card card-pad editor">
        <h2 class="section-title">编辑课程</h2>

        <label class="field">
          <span class="field-label">学习目标（每行一条）</span>
          <textarea v-model="form.objectives" class="input" rows="4"></textarea>
        </label>

        <label class="field">
          <span class="field-label">导语</span>
          <textarea v-model="form.intro" class="input" rows="4"></textarea>
        </label>

        <div class="field">
          <span class="field-label">分节讲解（逐节编辑，正文支持 $...$ 公式）</span>
          <div v-for="(section, index) in form.sections" :key="index" class="section-editor">
            <span class="muted small">第 {{ index + 1 }} 节</span>
            <input v-model="section.title" class="input" type="text" placeholder="小节标题" />
            <textarea v-model="section.content" class="input" rows="6"></textarea>
          </div>
        </div>

        <label class="field">
          <span class="field-label">小结与易错提醒</span>
          <textarea v-model="form.summary" class="input" rows="4"></textarea>
        </label>

        <div class="row wrap gap-12">
          <label class="field grow">
            <span class="field-label">例题题号（逗号分隔，最多 4 个）</span>
            <input v-model="form.exampleIds" class="input" type="text" />
          </label>
          <label class="field grow">
            <span class="field-label">变式题号（逗号分隔，最多 4 个）</span>
            <input v-model="form.variantIds" class="input" type="text" />
          </label>
        </div>

        <div class="row wrap gap-8">
          <button class="btn btn-primary" type="button" :disabled="saving" @click="save">
            {{ saving ? '保存中…' : '保存' }}
          </button>
          <button class="btn" type="button" @click="editing = false">取消</button>
        </div>
      </section>

      <section v-if="lesson.intro" class="card card-pad block">
        <h2 class="block-title">导语</h2>
        <p class="body-text"><MathText :text="lesson.intro" /></p>
      </section>

      <section v-if="lesson.sections.length" class="card card-pad block">
        <h2 class="block-title">分节讲解</h2>
        <article v-for="(section, index) in lesson.sections" :key="index" class="lesson-section">
          <h3 class="section-name">{{ index + 1 }}. {{ section.title }}</h3>
          <p class="body-text"><MathText :text="section.content" /></p>
        </article>
      </section>

      <section v-if="lesson.examples.length" class="card card-pad block">
        <h2 class="block-title">例题</h2>
        <article v-for="(question, index) in lesson.examples" :key="question.id" class="course-question">
          <div class="row wrap gap-6">
            <span class="q-index">例 {{ index + 1 }}</span>
            <span class="q-code">{{ question.code }}</span>
            <span class="chip">{{ question.type_label }}</span>
            <span class="chip">{{ question.difficulty_label }}</span>
            <span class="muted small">{{ question.source_label }}</span>
          </div>
          <p class="body-text"><MathText :text="figureStem(question)" /></p>
          <div v-if="question.figure_urls.length" class="figures">
            <figure v-for="url in question.figure_urls" :key="url" class="figure">
              <img :src="url" :alt="`例题配图 ${index + 1}`" loading="lazy" />
            </figure>
          </div>
          <details class="fold">
            <summary>查看答案与解析</summary>
            <p class="body-text"><strong>答案：</strong><MathText :text="question.answer" /></p>
            <p v-if="question.analysis" class="body-text">
              <strong>解析：</strong><MathText :text="question.analysis" />
            </p>
            <RouterLink class="q-link small" :to="`/questions/${question.id}`">查看完整题目 →</RouterLink>
          </details>
        </article>
      </section>

      <section v-if="lesson.variants.length" class="card card-pad block">
        <h2 class="block-title">变式练习</h2>
        <article v-for="(question, index) in lesson.variants" :key="question.id" class="course-question">
          <div class="row wrap gap-6">
            <span class="q-index">变 {{ index + 1 }}</span>
            <span class="q-code">{{ question.code }}</span>
            <span class="chip">{{ question.type_label }}</span>
            <span class="chip">{{ question.difficulty_label }}</span>
            <span class="muted small">{{ question.source_label }}</span>
          </div>
          <p class="body-text"><MathText :text="figureStem(question)" /></p>
          <div v-if="question.figure_urls.length" class="figures">
            <figure v-for="url in question.figure_urls" :key="url" class="figure">
              <img :src="url" :alt="`变式配图 ${index + 1}`" loading="lazy" />
            </figure>
          </div>
          <details class="fold">
            <summary>查看答案与解析</summary>
            <p class="body-text"><strong>答案：</strong><MathText :text="question.answer" /></p>
            <p v-if="question.analysis" class="body-text">
              <strong>解析：</strong><MathText :text="question.analysis" />
            </p>
            <RouterLink class="q-link small" :to="`/questions/${question.id}`">查看完整题目 →</RouterLink>
          </details>
        </article>
      </section>

      <section v-if="lesson.summary" class="card card-pad block">
        <h2 class="block-title">小结与易错</h2>
        <p class="body-text"><MathText :text="lesson.summary" /></p>
      </section>

      <section class="card card-pad block">
        <div class="row wrap gap-8">
          <RouterLink class="btn btn-primary" :to="`/questions?kp_id=${lesson.kp_id}`">
            去练习本考点题目
          </RouterLink>
          <RouterLink class="btn" to="/lessons">返回课程列表</RouterLink>
          <span class="spacer" />
          <span class="muted small">共 {{ lesson.practice_count }} 道相关题目</span>
        </div>
      </section>

      <section v-if="lesson.related_kps.length" class="block">
        <div class="section-head">
          <h2 class="section-title">同章考点</h2>
          <span class="muted small">{{ lesson.chapter_name }} 其他考点</span>
        </div>
        <div class="related-grid">
          <RouterLink
            v-for="kp in lesson.related_kps"
            :key="kp.kp_id"
            class="related-card card"
            :to="`/lessons/${kp.kp_id}`"
          >
            <span class="related-name">{{ kp.kp_name }}</span>
            <span class="row wrap gap-6">
              <span class="chip">{{ kp.question_count }} 题</span>
              <span class="chip" :class="kp.has_lesson ? 'chip-green' : ''">
                {{ kp.has_lesson ? '已建课程' : '待建课程' }}
              </span>
            </span>
          </RouterLink>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.missing {
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: flex-start;
}

.lesson-head {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.lesson-title {
  font-size: 26px;
}

.head-actions {
  padding-top: 4px;
}

.objectives ul {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
}

.objectives li {
  position: relative;
  padding-left: 16px;
  font-size: 14px;
  line-height: 1.75;
  color: var(--c-ink-soft);
}

.objectives li::before {
  content: "";
  position: absolute;
  left: 2px;
  top: 10px;
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--c-accent);
}

.block-title {
  font-size: 18px;
  margin-bottom: 12px;
  padding-left: 10px;
  border-left: 3px solid var(--c-accent);
}

.block {
  margin-top: 16px;
}

.body-text {
  font-size: 14.5px;
  line-height: 1.9;
  color: var(--c-ink-soft);
}

.body-text + .body-text {
  margin-top: 8px;
}

.lesson-section + .lesson-section {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px dashed var(--c-line);
}

.section-name {
  font-size: 16px;
  margin-bottom: 8px;
}

.course-question + .course-question {
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px dashed var(--c-line);
}

.course-question .body-text {
  margin-top: 10px;
}

.q-index {
  font-family: var(--font-serif);
  font-size: 14px;
  color: var(--c-primary);
}

.q-code {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--c-muted);
}

.figures {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 10px;
}

.figure {
  margin: 0;
  padding: 6px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fff;
}

.figure img {
  max-width: 100%;
  max-height: 300px;
  height: auto;
  display: block;
}

.fold {
  margin-top: 10px;
  padding: 8px 12px;
  border: 1px dashed var(--c-line-strong);
  border-radius: var(--radius-md);
  background: #fbfcfd;
}

.fold summary {
  cursor: pointer;
  font-size: 13px;
  color: var(--c-primary);
}

.fold .body-text {
  margin-top: 10px;
}

.q-link {
  display: inline-block;
  margin-top: 8px;
  color: var(--c-primary);
}

.q-link:hover {
  text-decoration: underline;
}

.related-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(180px, 1fr));
  gap: 10px;
}

.related-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 14px 16px;
  transition: border-color 0.18s ease, transform 0.18s ease;
}

.related-card:hover {
  border-color: #c8d6e5;
  transform: translateY(-1px);
}

.related-name {
  font-size: 14px;
  font-weight: 600;
}

.notice {
  display: inline-block;
  margin-top: 14px;
  padding: 4px 12px;
}

.editor {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-top: 16px;
}

.editor textarea.input {
  resize: vertical;
  line-height: 1.7;
}

.section-editor {
  display: flex;
  flex-direction: column;
  gap: 6px;
  margin-top: 10px;
  padding: 10px;
  border: 1px dashed var(--c-line);
  border-radius: var(--radius-md);
}

.field.grow {
  flex: 1;
  min-width: 220px;
}
</style>
