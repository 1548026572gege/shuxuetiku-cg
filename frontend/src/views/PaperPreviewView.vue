<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import type { RealPaperDetail, RealPaperQuestion } from '../api/types'
import MathText from '../components/MathText.vue'
import { PAPER_VERSIONS } from '../constants'

type Version = 'question' | 'answer' | 'analysis'

const route = useRoute()
const router = useRouter()

const paper = ref<RealPaperDetail | null>(null)
const loading = ref(true)
const error = ref('')
const version = ref<Version>('question')
const today = new Date().toLocaleDateString('zh-CN')

const year = computed(() => Number(route.query.year) || 0)
const paperName = computed(() => (route.query.paper as string | undefined) ?? '')
const versionLabel = computed(
  () => PAPER_VERSIONS.find((item) => item.value === version.value)?.label ?? '题目版',
)

const practiceLink = computed(() => {
  const params = new URLSearchParams()
  if (year.value) params.set('year', String(year.value))
  if (paperName.value) params.set('paper', paperName.value)
  return `/questions?${params.toString()}`
})

const examLink = computed(() => {
  const params = new URLSearchParams()
  if (year.value) params.set('year', String(year.value))
  if (paperName.value) params.set('paper', paperName.value)
  return `/exams/run?${params.toString()}`
})

function numberOffset(sectionIndex: number): number {
  if (!paper.value) return 0
  return paper.value.sections
    .slice(0, sectionIndex)
    .reduce((sum, section) => sum + section.items.length, 0)
}

function displayStem(item: RealPaperQuestion): string {
  return item.figure_urls?.length ? item.stem.replace(/\s*（配图见原卷）\s*$/, '') : item.stem
}

function isLong(questionType: number): boolean {
  return [4, 5, 6].includes(questionType)
}

function setVersion(next: Version) {
  version.value = next
  router.replace({ query: { ...route.query, version: next } })
}

function printPaper() {
  window.print()
}

async function load() {
  if (!year.value) {
    error.value = '缺少年份参数，请从真题卷库进入'
    loading.value = false
    return
  }
  loading.value = true
  error.value = ''
  try {
    paper.value = await api.getRealPaper(year.value, paperName.value || null)
  } catch (err) {
    paper.value = null
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  document.body.classList.add('print-mode')
  const queryVersion = route.query.version
  if (queryVersion === 'answer' || queryVersion === 'analysis') version.value = queryVersion
  load()
})

onUnmounted(() => {
  document.body.classList.remove('print-mode')
})

watch(() => [route.query.year, route.query.paper], load)
</script>

<template>
  <div class="preview-root">
    <div class="preview-toolbar">
      <RouterLink class="btn btn-sm" to="/papers">← 真题卷库</RouterLink>
      <div class="version-group">
        <button
          v-for="item in PAPER_VERSIONS"
          :key="item.value"
          class="btn btn-sm"
          :class="{ 'btn-primary': version === item.value }"
          @click="setVersion(item.value as Version)"
        >
          {{ item.label }}
        </button>
      </div>
      <span class="spacer" />
      <RouterLink v-if="year" class="btn btn-sm" :to="practiceLink">逐题练习</RouterLink>
      <RouterLink v-if="year" class="btn btn-sm" :to="examLink">限时模拟</RouterLink>
      <button class="btn btn-sm btn-primary" @click="printPaper">打印 / 另存为 PDF</button>
    </div>

    <p v-if="loading" class="loading">正在加载整卷…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>

    <div v-else-if="paper" class="sheet">
      <header class="sheet-head">
        <h1 class="sheet-title">{{ paper.title }}</h1>
        <div class="sheet-meta">
          <span>共 {{ paper.question_count }} 小题</span>
          <span v-if="paper.total_score > 0">满分：{{ paper.total_score }} 分</span>
          <span>{{ versionLabel }}</span>
        </div>
        <div class="fill-line">
          <span>姓名：</span>
          <span>班级：</span>
          <span>学号：</span>
          <span>得分：</span>
        </div>
      </header>

      <section v-for="(section, sectionIndex) in paper.sections" :key="section.question_type" class="sheet-section">
        <h2 class="section-head">
          {{ section.type_label }}（共 {{ section.items.length }} 小题{{
            section.has_score ? `，共 ${section.score} 分` : ''
          }}）
        </h2>

        <article
          v-for="(item, index) in section.items"
          :key="item.id"
          class="question"
          :class="{ long: isLong(section.question_type) && version !== 'question' }"
        >
          <div class="q-line">
            <a
              class="q-no"
              :href="`/questions/${item.id}`"
              target="_blank"
              rel="noopener"
              :title="`查看题目详情：${item.code}`"
            >
              {{ numberOffset(sectionIndex) + index + 1 }}.
            </a>
            <div class="q-stem"><MathText :text="displayStem(item)" /></div>
            <span v-if="item.score != null" class="q-score">（{{ item.score }} 分）</span>
          </div>

          <div v-if="item.figure_urls?.length" class="figures">
            <img
              v-for="(url, figureIndex) in item.figure_urls"
              :key="url"
              :src="url"
              :alt="`题目配图 ${figureIndex + 1}`"
            />
          </div>

          <div v-if="item.options?.length" class="options">
            <div v-for="option in item.options" :key="option.key" class="opt">
              <span class="opt-key">{{ option.key }}.</span>
              <MathText :text="option.text" />
            </div>
          </div>

          <div v-if="version === 'question' && isLong(section.question_type)" class="answer-space"></div>

          <div v-if="version !== 'question' && item.answer" class="answer-block">
            <span class="tag">答案</span><MathText :text="item.answer" />
          </div>

          <div
            v-if="
              version === 'analysis' &&
              (item.analysis || item.board_content || item.tips || item.pitfalls || item.summary)
            "
            class="analysis-block"
          >
            <template v-if="item.analysis">
              <p class="analysis-title">分步解析</p>
              <p><MathText :text="item.analysis" /></p>
            </template>
            <template v-if="item.board_content">
              <p class="analysis-title">板书过程</p>
              <p><MathText :text="item.board_content" /></p>
            </template>
            <template v-if="item.tips">
              <p class="analysis-title">答题技巧</p>
              <p><MathText :text="item.tips" /></p>
            </template>
            <template v-if="item.pitfalls">
              <p class="analysis-title">易错提醒</p>
              <p><MathText :text="item.pitfalls" /></p>
            </template>
            <template v-if="item.summary">
              <p class="analysis-title">方法总结</p>
              <p><MathText :text="item.summary" /></p>
            </template>
          </div>
        </article>
      </section>

      <footer class="sheet-foot">
        本试卷由数学题库系统生成 · {{ today }} · {{ versionLabel }} · 仅供教学与学习使用
      </footer>
    </div>
  </div>
</template>

<style scoped>
.preview-root {
  min-height: 100vh;
  background: #eef1f5;
  padding-bottom: 40px;
}

.preview-toolbar {
  position: sticky;
  top: 0;
  z-index: 30;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding: 10px 20px;
  background: #fff;
  border-bottom: 1px solid var(--c-line);
}

.version-group {
  display: flex;
  gap: 6px;
}

.sheet {
  width: 210mm;
  min-height: 297mm;
  margin: 24px auto;
  padding: 16mm 15mm;
  background: #fff;
  box-shadow: 0 8px 30px rgba(27, 36, 48, 0.12);
  font-family: var(--font-serif);
  font-size: 15px;
  line-height: 1.95;
  color: #111;
}

.sheet-head {
  text-align: center;
  border-bottom: 2px solid #222;
  padding-bottom: 10px;
  margin-bottom: 14px;
}

.sheet-title {
  font-size: 24px;
  letter-spacing: 0.08em;
  margin-bottom: 4px;
}

.sheet-meta {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 8px 24px;
  font-size: 12.5px;
  color: #333;
}

.fill-line {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  margin-top: 10px;
  font-size: 12.5px;
}

.fill-line span {
  border-bottom: 1px solid #333;
  min-width: 110px;
  text-align: center;
  padding-bottom: 2px;
}

.section-head {
  font-size: 16px;
  font-weight: 700;
  margin: 18px 0 8px;
}

.question {
  margin-bottom: 14px;
  break-inside: avoid;
  page-break-inside: avoid;
}

.question.long {
  break-inside: auto;
  page-break-inside: auto;
}

.q-line {
  display: flex;
  align-items: flex-start;
  gap: 4px;
}

.q-no {
  font-weight: 700;
  min-width: 26px;
  color: inherit;
}

.q-no:hover {
  color: var(--c-primary);
  text-decoration: underline;
}

.q-stem {
  flex: 1;
  min-width: 0;
}

.q-score {
  font-size: 12px;
  color: #555;
  white-space: nowrap;
}

.figures {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 10px;
  margin: 4px 0 0 26px;
}

.figures img {
  max-width: 100%;
  max-height: 62mm;
  padding: 3px;
  border: 1px solid #e2e2e2;
  background: #fff;
}

.options {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 2px 18px;
  margin: 4px 0 0 26px;
  font-size: 14px;
}

.opt {
  display: flex;
  gap: 6px;
}

.opt-key {
  font-weight: 700;
}

.answer-space {
  height: 42mm;
  margin: 4px 0 0 26px;
  border-bottom: 1px dashed #ddd;
}

.answer-block {
  margin: 6px 0 0 26px;
  padding: 8px 10px;
  background: #f4f9f5;
  border-left: 3px solid #4c8a67;
  font-size: 13.5px;
  break-inside: avoid;
}

.analysis-block {
  margin: 6px 0 0 26px;
  padding: 8px 10px;
  background: #f6f8fb;
  border-left: 3px solid #4d7ba3;
  font-size: 13.5px;
}

.analysis-title {
  font-weight: 700;
  color: #1f4e79;
  margin: 4px 0 2px;
}

.tag {
  font-weight: 700;
  color: #1f4e79;
  margin-right: 6px;
}

.sheet-foot {
  margin-top: 18px;
  padding-top: 8px;
  border-top: 1px solid #ccc;
  font-size: 11px;
  color: #666;
  text-align: center;
}

@media (max-width: 900px) {
  .sheet {
    width: auto;
    min-height: auto;
    margin: 12px;
    padding: 20px;
  }

  .options {
    grid-template-columns: 1fr;
  }
}

@media print {
  .preview-root {
    background: #fff;
    padding: 0;
  }

  .preview-toolbar {
    display: none;
  }

  .sheet {
    width: auto;
    min-height: auto;
    margin: 0;
    padding: 0;
    box-shadow: none;
  }

  .q-no {
    text-decoration: none;
  }
}
</style>

<style>
@page {
  size: A4;
  margin: 16mm 15mm;
}
</style>
