<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import type { PaperDetail, PaperItem } from '../api/types'
import MathText from '../components/MathText.vue'
import { PAPER_VERSIONS, SECTION_ORDER } from '../constants'

type Version = 'question' | 'answer' | 'analysis'

const route = useRoute()
const router = useRouter()

const paper = ref<PaperDetail | null>(null)
const loading = ref(true)
const error = ref('')
const version = ref<Version>('question')
const today = new Date().toLocaleDateString('zh-CN')

const versionLabel = computed(
  () => PAPER_VERSIONS.find((item) => item.value === version.value)?.label ?? '题目版',
)

const groups = computed(() => {
  if (!paper.value) return [] as { type: number; label: string; items: PaperItem[]; score: number }[]
  const map = new Map<number, PaperItem[]>()
  for (const item of paper.value.items) {
    const list = map.get(item.question_type) ?? []
    list.push(item)
    map.set(item.question_type, list)
  }
  return Array.from(map.entries())
    .sort((a, b) => (SECTION_ORDER[a[0]] ?? 9) - (SECTION_ORDER[b[0]] ?? 9))
    .map(([type, items]) => ({
      type,
      label: items[0]?.question.type_label ?? '综合题',
      items,
      score: items.reduce((sum, item) => sum + Number(item.score ?? 0), 0),
    }))
})

function numberOffset(groupIndex: number): number {
  return groups.value.slice(0, groupIndex).reduce((sum, group) => sum + group.items.length, 0)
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

onMounted(async () => {
  document.body.classList.add('print-mode')
  const queryVersion = route.query.version
  if (queryVersion === 'answer' || queryVersion === 'analysis') version.value = queryVersion
  try {
    paper.value = await api.getPaper(Number(route.params.id))
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
})

onUnmounted(() => {
  document.body.classList.remove('print-mode')
})
</script>

<template>
  <div class="print-root">
    <div class="print-toolbar">
      <button class="btn btn-sm" @click="setVersion('question')" :class="{ 'btn-primary': version === 'question' }">
        题目版
      </button>
      <button class="btn btn-sm" @click="setVersion('answer')" :class="{ 'btn-primary': version === 'answer' }">
        答案版
      </button>
      <button class="btn btn-sm" @click="setVersion('analysis')" :class="{ 'btn-primary': version === 'analysis' }">
        解析版
      </button>
      <span class="spacer" />
      <RouterLink v-if="paper" class="btn btn-sm" :to="`/papers/custom/${paper.id}`">返回试卷</RouterLink>
      <button class="btn btn-sm btn-primary" @click="printPaper">打印 / 另存为 PDF</button>
    </div>

    <p v-if="loading" class="loading">正在加载试卷…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>

    <div v-else-if="paper" class="sheet">
      <header class="sheet-head">
        <h1 class="sheet-title">{{ paper.title }}</h1>
        <p v-if="paper.subtitle" class="sheet-subtitle">{{ paper.subtitle }}</p>
        <div class="sheet-meta">
          <span>满分：{{ paper.total_score }} 分</span>
          <span v-if="paper.duration">考试时间：{{ paper.duration }} 分钟</span>
          <span>共 {{ paper.question_count }} 小题</span>
          <span v-if="paper.stage">复习阶段：{{ paper.stage }}</span>
        </div>
        <div class="fill-line">
          <span>姓名：</span>
          <span>班级：</span>
          <span>学号：</span>
          <span>得分：</span>
        </div>
      </header>

      <section v-for="(group, groupIndex) in groups" :key="group.type" class="sheet-section">
        <h2 class="section-head">
          {{ group.label }}（共 {{ group.items.length }} 小题，共 {{ group.score }} 分）
        </h2>

        <article
          v-for="(item, index) in group.items"
          :key="item.id"
          class="question"
          :class="{ long: isLong(item.question_type) && version === 'analysis' }"
        >
          <div class="q-line">
            <span class="q-no">{{ numberOffset(groupIndex) + index + 1 }}.</span>
            <div class="q-stem"><MathText :text="item.question.stem" /></div>
            <span class="q-score">（{{ item.score }} 分）</span>
          </div>

          <div v-if="item.question.options?.length" class="options">
            <div v-for="option in item.question.options" :key="option.key" class="opt">
              <span class="opt-key">{{ option.key }}.</span>
              <MathText :text="option.text" />
            </div>
          </div>

          <div v-if="version === 'question' && isLong(item.question_type)" class="answer-space"></div>

          <div v-if="version !== 'question'" class="answer-block">
            <span class="tag">答案</span>{{ item.question.answer }}
          </div>

          <div v-if="version === 'analysis'" class="analysis-block">
            <template v-if="item.question.analysis">
              <p class="analysis-title">分步解析</p>
              <p><MathText :text="item.question.analysis" /></p>
            </template>
            <template v-if="item.question.board_content">
              <p class="analysis-title">板书过程</p>
              <p><MathText :text="item.question.board_content" /></p>
            </template>
            <template v-if="item.question.tips">
              <p class="analysis-title">答题技巧</p>
              <p><MathText :text="item.question.tips" /></p>
            </template>
            <template v-if="item.question.pitfalls">
              <p class="analysis-title">易错提醒</p>
              <p><MathText :text="item.question.pitfalls" /></p>
            </template>
            <template v-if="item.question.summary">
              <p class="analysis-title">方法总结</p>
              <p><MathText :text="item.question.summary" /></p>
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
.print-root {
  min-height: 100vh;
  background: #eef1f5;
  padding-bottom: 40px;
}

.print-toolbar {
  position: sticky;
  top: 0;
  z-index: 30;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 20px;
  background: #fff;
  border-bottom: 1px solid var(--c-line);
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

.sheet-subtitle {
  font-size: 13px;
  color: #555;
  margin-bottom: 8px;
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
  .print-root {
    background: #fff;
    padding: 0;
  }

  .print-toolbar {
    display: none;
  }

  .sheet {
    width: auto;
    min-height: auto;
    margin: 0;
    padding: 0;
    box-shadow: none;
  }
}
</style>
