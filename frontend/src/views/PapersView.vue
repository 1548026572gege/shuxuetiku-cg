<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { PaperGroup, PaperSummary } from '../api/types'

const papers = ref<PaperGroup[]>([])
const myPapers = ref<PaperSummary[]>([])
const loading = ref(true)
const error = ref('')

const years = computed(() => {
  const map = new Map<number, PaperGroup[]>()
  for (const item of papers.value) {
    if (item.year == null) continue
    const list = map.get(item.year) ?? []
    list.push(item)
    map.set(item.year, list)
  }
  return Array.from(map.entries())
    .sort((a, b) => b[0] - a[0])
    .map(([year, items]) => ({
      year,
      items,
      questionCount: items.reduce((sum, item) => sum + item.question_count, 0),
      paperCount: items.length,
    }))
})

function previewLink(paper: PaperGroup): string {
  return `/papers/real?year=${paper.year}&paper=${encodeURIComponent(paper.paper ?? '')}`
}

function practiceLink(paper: PaperGroup): string {
  return `/questions?year=${paper.year}&paper=${encodeURIComponent(paper.paper ?? '')}`
}

function examLink(paper: PaperGroup): string {
  return `/exams/run?year=${paper.year}&paper=${encodeURIComponent(paper.paper ?? '')}`
}

onMounted(async () => {
  try {
    const [paperData, myPaperData] = await Promise.all([api.getPapers(), api.listPapers()])
    papers.value = paperData
    myPapers.value = myPaperData
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">真题卷库</h1>
        <p class="page-subtitle">按年份与卷别还原真实试卷结构；也可按考点与难度智能组卷并导出 PDF</p>
      </div>
      <div class="row gap-8">
        <RouterLink class="btn" to="/exams">模拟成绩</RouterLink>
        <RouterLink class="btn btn-primary" to="/papers/assemble">智能组卷 / 导出试卷</RouterLink>
      </div>
    </div>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载试卷…</p>

    <template v-else>
      <section v-if="myPapers.length" class="my-papers">
        <div class="section-head">
          <h2 class="section-title">我的试卷</h2>
          <span class="muted small">{{ myPapers.length }} 份</span>
        </div>
        <div class="my-grid">
          <RouterLink
            v-for="paper in myPapers"
            :key="paper.id"
            :to="`/papers/custom/${paper.id}`"
            class="my-card card"
          >
            <div class="row wrap gap-6">
              <span class="chip chip-accent">自建</span>
              <span v-if="paper.stage" class="chip">{{ paper.stage }}</span>
              <span class="spacer" />
              <span class="muted small">{{ paper.created_at.slice(0, 10) }}</span>
            </div>
            <h3 class="my-title">{{ paper.title }}</h3>
            <p v-if="paper.subtitle" class="muted small my-subtitle">{{ paper.subtitle }}</p>
            <div class="row wrap gap-8 my-meta">
              <span class="muted small">{{ paper.question_count }} 题 · {{ paper.total_score }} 分</span>
              <span class="spacer" />
              <span class="my-action">查看 / 导出 →</span>
            </div>
          </RouterLink>
        </div>
      </section>

      <div class="year-list">
        <section v-for="group in years" :key="group.year" class="year-block">
          <div class="year-head">
            <h2 class="year-title">{{ group.year }}</h2>
            <span class="muted small">{{ group.paperCount }} 套试卷 · {{ group.questionCount }} 道题目</span>
          </div>

          <div class="paper-grid">
            <div v-for="paper in group.items" :key="`${paper.year}-${paper.paper}`" class="paper-card card">
              <div class="paper-year">{{ paper.year }}</div>
              <div class="paper-info">
                <h3 class="paper-name">
                  <RouterLink :to="previewLink(paper)">{{ paper.paper ?? '未标注卷别' }}</RouterLink>
                </h3>
                <p class="paper-meta small muted">
                  {{ paper.question_count }} 题<span v-if="paper.total_score > 0"> · 合计 {{ paper.total_score }} 分</span>
                </p>
                <div class="paper-links">
                  <RouterLink class="paper-action" :to="previewLink(paper)">整卷预览 →</RouterLink>
                  <RouterLink class="paper-action" :to="examLink(paper)">限时模拟</RouterLink>
                  <RouterLink class="paper-sub-action" :to="practiceLink(paper)">逐题练习</RouterLink>
                </div>
              </div>
            </div>
          </div>
        </section>

        <p v-if="!years.length" class="empty">暂无试卷数据</p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.my-papers {
  margin-bottom: 30px;
}

.my-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
}

.my-card {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  background: linear-gradient(150deg, #fbfdff 0%, #ffffff 60%);
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.my-card:hover {
  border-color: #c8d6e5;
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.my-title {
  font-size: 16px;
  line-height: 1.5;
}

.my-subtitle {
  line-height: 1.6;
}

.my-meta {
  margin-top: auto;
  padding-top: 8px;
  border-top: 1px dashed var(--c-line);
}

.my-action {
  font-size: 12.5px;
  color: var(--c-primary);
}

.year-list {
  display: flex;
  flex-direction: column;
  gap: 30px;
}

.year-head {
  display: flex;
  align-items: baseline;
  gap: 14px;
  padding-bottom: 10px;
  margin-bottom: 14px;
  border-bottom: 1px solid var(--c-line);
}

.year-title {
  font-size: 26px;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.paper-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
}

.paper-card {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 16px 18px;
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.paper-card:hover {
  border-color: #c8d6e5;
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.paper-year {
  display: grid;
  place-items: center;
  width: 52px;
  height: 52px;
  border-radius: 12px;
  background: var(--c-primary-soft);
  color: var(--c-primary);
  font-family: var(--font-serif);
  font-size: 13px;
  letter-spacing: 0.02em;
  flex-shrink: 0;
}

.paper-info {
  flex: 1;
  min-width: 0;
}

.paper-name {
  font-size: 16px;
  margin-bottom: 2px;
}

.paper-name a {
  color: inherit;
}

.paper-name a:hover {
  color: var(--c-primary);
}

.paper-meta {
  line-height: 1.5;
}

.paper-links {
  display: flex;
  align-items: center;
  gap: 16px;
  margin-top: 8px;
}

.paper-action {
  font-size: 12.5px;
  color: var(--c-accent);
  white-space: nowrap;
}

.paper-sub-action {
  font-size: 12.5px;
  color: var(--c-muted);
  white-space: nowrap;
}

.paper-sub-action:hover {
  color: var(--c-primary);
  text-decoration: underline;
}
</style>
