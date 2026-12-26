<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api } from '../api'
import type { PaperDetail, PaperItem } from '../api/types'
import MathText from '../components/MathText.vue'
import { PAPER_VERSIONS, SECTION_ORDER } from '../constants'

const route = useRoute()
const router = useRouter()

const paper = ref<PaperDetail | null>(null)
const loading = ref(true)
const error = ref('')
const downloading = ref('')
const busyItem = ref<number | null>(null)

const paperId = computed(() => Number(route.params.id))

const grouped = computed(() => {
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

const numbering = computed(() => {
  const result = new Map<number, number>()
  let index = 0
  for (const group of grouped.value) {
    for (const item of group.items) {
      index += 1
      result.set(item.id, index)
    }
  }
  return result
})

async function load() {
  loading.value = true
  error.value = ''
  try {
    paper.value = await api.getPaper(paperId.value)
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

function openPrint(version = 'question') {
  window.open(
    router.resolve({ path: `/papers/custom/${paperId.value}/print`, query: { version } }).href,
    '_blank',
  )
}

async function downloadPdf(version: string) {
  await downloadFile(
    `/api/papers/custom/${paperId.value}/export.pdf?version=${version}`,
    `${paper.value?.title ?? '试卷'}-${versionLabel(version)}.pdf`,
    version,
    'PDF 生成失败，可改用“打印预览 → 另存为 PDF”',
  )
}

/** LaTeX 版 PDF：后端用 Tectonic 编译，首次编译会下载宏包，耗时较长 */
async function downloadLatex(version: string) {
  await downloadFile(
    `/api/papers/custom/${paperId.value}/export-latex.pdf?version=${version}`,
    `${paper.value?.title ?? '试卷'}-${versionLabel(version)}-LaTeX.pdf`,
    `latex-${version}`,
    'LaTeX 编译失败，详见部署文档 8.8',
  )
}

/** 只取 LaTeX 源码，便于本地改版式后自行编译 */
async function downloadTex(version: string) {
  await downloadFile(
    `/api/papers/custom/${paperId.value}/export.tex?version=${version}`,
    `${paper.value?.title ?? '试卷'}-${versionLabel(version)}.tex`,
    'tex',
    '源码导出失败',
  )
}

function versionLabel(version: string): string {
  return PAPER_VERSIONS.find((item) => item.value === version)?.label ?? '题目版'
}

async function downloadFile(url: string, filename: string, key: string, fallback: string) {
  if (!paper.value) return
  downloading.value = key
  error.value = ''
  try {
    const response = await fetch(url)
    if (!response.ok) {
      const data = (await response.json().catch(() => null)) as { detail?: string } | null
      throw new Error(data?.detail ?? fallback)
    }
    const blob = await response.blob()
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = filename
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 5000)
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    downloading.value = ''
  }
}

async function updateScore(item: PaperItem) {
  if (!paper.value) return
  busyItem.value = item.id
  try {
    paper.value = await api.updatePaperItem(paperId.value, item.id, Number(item.score ?? 0))
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    busyItem.value = null
  }
}

async function removeItem(item: PaperItem) {
  if (!paper.value) return
  busyItem.value = item.id
  try {
    paper.value = await api.removePaperItem(paperId.value, item.id)
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    busyItem.value = null
  }
}

async function removePaper() {
  if (!paper.value) return
  if (!window.confirm(`确认删除试卷「${paper.value.title}」？`)) return
  try {
    await api.deletePaper(paperId.value)
    router.push('/papers')
  } catch (err) {
    error.value = (err as Error).message
  }
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <nav class="breadcrumb small">
      <RouterLink to="/papers">真题卷库</RouterLink>
      <span class="sep">/</span>
      <span>我的试卷</span>
    </nav>

    <p v-if="loading" class="loading">正在加载试卷…</p>
    <p v-else-if="error && !paper" class="empty">加载失败：{{ error }}</p>

    <template v-else-if="paper">
      <div class="paper-head card card-pad">
        <div>
          <h1 class="page-title">{{ paper.title }}</h1>
          <p v-if="paper.subtitle" class="muted paper-subtitle">{{ paper.subtitle }}</p>
          <div class="row wrap gap-8 meta-row">
            <span class="chip chip-primary">共 {{ paper.question_count }} 题</span>
            <span class="chip chip-accent">满分 {{ paper.total_score }} 分</span>
            <span v-if="paper.duration" class="chip">建议 {{ paper.duration }} 分钟</span>
            <span v-if="paper.stage" class="chip">{{ paper.stage }}</span>
          </div>
        </div>

        <div class="action-group">
          <button class="btn" @click="openPrint('question')">整卷预览 / 打印</button>
          <RouterLink class="btn" :to="`/papers/custom/${paperId}/blueprint`">双向细目表</RouterLink>
          <RouterLink class="btn" :to="`/papers/custom/${paperId}/answer-sheet`">答题卡</RouterLink>
          <button
            v-for="version in PAPER_VERSIONS"
            :key="version.value"
            class="btn"
            :class="{ 'btn-primary': version.value === 'analysis' }"
            :disabled="!!downloading"
            @click="downloadPdf(version.value)"
          >
            {{ downloading === version.value ? '生成中…' : `导出${version.label}PDF` }}
          </button>
          <span class="latex-group">
            <span class="muted small">LaTeX</span>
            <button
              v-for="version in PAPER_VERSIONS"
              :key="`tex-${version.value}`"
              class="btn btn-sm"
              :disabled="!!downloading"
              :title="`用 Tectonic 编译${version.label}版 PDF`"
              @click="downloadLatex(version.value)"
            >
              {{ downloading === `latex-${version.value}` ? '编译中…' : version.label }}
            </button>
            <button class="btn btn-sm" :disabled="!!downloading" @click="downloadTex('question')">
              .tex 源码
            </button>
          </span>
        </div>
      </div>

      <p v-if="error" class="error-box">{{ error }}</p>

      <section v-for="group in grouped" :key="group.type" class="group card">
        <div class="group-bar">
          <strong>{{ group.label }}</strong>
          <span class="muted small">{{ group.items.length }} 题 · 共 {{ group.score }} 分</span>
        </div>

        <ol class="item-list">
          <li v-for="item in group.items" :key="item.id" class="paper-item">
            <span class="item-no">{{ numbering.get(item.id) }}</span>
            <div class="item-body">
              <div class="row wrap gap-6">
                <span class="chip">{{ item.question.origin }}</span>
                <span class="chip">{{ item.question.difficulty_label }}</span>
                <span v-if="item.question.primary_kp" class="chip chip-primary">
                  {{ item.question.primary_kp.name }}
                </span>
                <span class="muted small">{{ item.question.code }}</span>
                <span class="spacer" />
                <span class="score-field">
                  分值
                  <input
                    v-model.number="item.score"
                    class="input score-input"
                    type="number"
                    min="0"
                    max="30"
                    :disabled="busyItem === item.id"
                    @change="updateScore(item)"
                  />
                </span>
                <RouterLink class="link sm" :to="`/questions/${item.question_id}`">查看题目</RouterLink>
                <button class="btn btn-sm btn-ghost" :disabled="busyItem === item.id" @click="removeItem(item)">
                  移除
                </button>
              </div>
              <p class="item-stem"><MathText :text="item.question.stem" /></p>
            </div>
          </li>
        </ol>
      </section>

      <div class="row gap-8 footer-actions">
        <RouterLink class="btn" to="/papers/assemble">重新组卷</RouterLink>
        <button class="btn btn-ghost" @click="removePaper">删除试卷</button>
        <span class="spacer" />
        <span class="muted small">对外发布前请核对题目来源与解析准确性</span>
      </div>
    </template>
  </div>
</template>

<style scoped>
.breadcrumb {
  display: flex;
  gap: 8px;
  align-items: center;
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

.paper-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 18px;
  flex-wrap: wrap;
}

.paper-subtitle {
  margin-top: 4px;
  font-size: 13.5px;
}

.meta-row {
  margin-top: 10px;
}

.action-group {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.latex-group {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-left: 4px;
  padding-left: 10px;
  border-left: 1px dashed var(--c-line, #e5e6eb);
}

.error-box {
  margin-top: 14px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: var(--c-red-soft);
  color: var(--c-red);
  font-size: 13px;
}

.group {
  margin-top: 16px;
  overflow: hidden;
}

.group-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 20px;
  background: #fafbfc;
  border-bottom: 1px solid var(--c-line);
}

.item-list {
  padding: 4px 20px 10px;
}

.paper-item {
  display: flex;
  gap: 12px;
  padding: 14px 0;
  border-bottom: 1px dashed var(--c-line);
}

.paper-item:last-child {
  border-bottom: none;
}

.item-no {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--c-primary);
  min-width: 22px;
  padding-top: 2px;
}

.item-body {
  flex: 1;
  min-width: 0;
}

.item-stem {
  margin-top: 8px;
  font-size: 14.5px;
  line-height: 1.85;
}

.score-field {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
  color: var(--c-muted);
}

.score-input {
  width: 62px;
  padding: 4px 6px;
  text-align: center;
}

.link.sm {
  font-size: 12.5px;
  color: var(--c-primary);
}

.link.sm:hover {
  text-decoration: underline;
}

.footer-actions {
  margin-top: 22px;
}
</style>
