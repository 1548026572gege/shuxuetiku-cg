<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import type { AnswerSheetSpec } from '../api/types'
import {
  answerSheetFileName,
  buildAnswerSheetPdf,
  renderAnswerSheet,
  supportsLosslessPdf,
  type SheetLineStyle,
} from '../utils/answer-sheet'

const route = useRoute()
const paperId = Number(route.params.id)

const spec = ref<AnswerSheetSpec | null>(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')

const lineStyle = ref<SheetLineStyle>('rule')
const ppm = ref(8)
const pdfMode = ref<'lossless' | 'jpeg'>(supportsLosslessPdf() ? 'lossless' : 'jpeg')
const busy = ref(false)

const front = ref<HTMLCanvasElement | null>(null)
const back = ref<HTMLCanvasElement | null>(null)

const structureText = computed(() => {
  const data = spec.value
  if (!data) return ''
  const parts = [`单选 ${data.single.count}`, `多选 ${data.multi.count}`, `填空 ${data.blank.count}`]
  parts.push(`解答 ${data.solve_scores.length}`)
  return parts.join(' + ')
})

function draw() {
  const data = spec.value
  const c1 = front.value
  const c2 = back.value
  if (!data || !c1 || !c2) return
  try {
    renderAnswerSheet([c1, c2], data, { ppm: ppm.value, lineStyle: lineStyle.value })
    error.value = ''
  } catch (err) {
    error.value = `答题卡绘制失败：${(err as Error).message}`
  }
}

onMounted(async () => {
  try {
    spec.value = await api.getAnswerSheet(paperId)
  } catch (err) {
    error.value = `加载失败：${(err as Error).message}`
  } finally {
    loading.value = false
    await nextTick()
    draw()
  }
})

watch([lineStyle, ppm], draw)

async function downloadPdf() {
  const data = spec.value
  const c1 = front.value
  const c2 = back.value
  if (!data || !c1 || !c2) return
  busy.value = true
  try {
    const blob = await buildAnswerSheetPdf([c1, c2], {
      lossless: pdfMode.value === 'lossless',
      title: `${data.title} 答题卡`,
    })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${answerSheetFileName(data.title, '')}_A3两页.pdf`
    document.body.appendChild(a)
    a.click()
    document.body.removeChild(a)
    setTimeout(() => URL.revokeObjectURL(url), 6000)
    notice.value = `已下载 PDF（${Math.round(blob.size / 1024)} KB）`
  } catch (err) {
    error.value = `生成 PDF 失败：${(err as Error).message}`
  } finally {
    busy.value = false
  }
}

function downloadPng(index: 0 | 1) {
  const data = spec.value
  const canvas = index === 0 ? front.value : back.value
  if (!data || !canvas) return
  const a = document.createElement('a')
  a.href = canvas.toDataURL('image/png')
  a.download = `${answerSheetFileName(data.title, '')}_第${index + 1}页.png`
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
}

function printSheet() {
  if (ppm.value < 8) notice.value = '建议先切到 200 或 300 dpi，打印线条更实'
  setTimeout(() => window.print(), 320)
}
</script>

<template>
  <div class="sheet-page">
    <div class="sheet-toolbar">
      <div class="title-group">
        <RouterLink class="btn btn-sm" :to="`/papers/custom/${paperId}`">返回试卷</RouterLink>
        <h1 class="page-title">答题卡 · {{ spec?.title ?? '加载中…' }}</h1>
      </div>
      <div class="controls">
        <div class="field">
          <label for="lineStyle">解答区</label>
          <select id="lineStyle" v-model="lineStyle">
            <option value="rule">浅横线</option>
            <option value="blank">纯空白</option>
            <option value="grid">方格稿纸</option>
          </select>
        </div>
        <div class="field">
          <label for="ppm">清晰度</label>
          <select id="ppm" v-model.number="ppm">
            <option :value="6">150 dpi</option>
            <option :value="8">200 dpi</option>
            <option :value="12">300 dpi</option>
          </select>
        </div>
        <div class="field">
          <label for="pdfMode">PDF 编码</label>
          <select id="pdfMode" v-model="pdfMode">
            <option value="lossless">无损</option>
            <option value="jpeg">JPEG</option>
          </select>
        </div>
        <button class="btn" @click="printSheet">打印</button>
        <button class="btn btn-primary" :disabled="busy || !spec" @click="downloadPdf">
          {{ busy ? '生成中…' : '下载 PDF（A3 两页）' }}
        </button>
      </div>
    </div>

    <p v-if="loading" class="loading">正在生成答题卡…</p>
    <p v-if="error" class="error-box">{{ error }}</p>
    <p v-if="notice" class="notice-box">{{ notice }}</p>

    <div v-if="spec" class="sheet-meta card card-pad">
      <span class="chip chip-primary">{{ structureText }}</span>
      <span class="chip chip-accent">满分 {{ spec.total_score }} 分</span>
      <span v-if="spec.duration" class="chip">建议 {{ spec.duration }} 分钟</span>
      <span class="chip">A3 竖版 297×420 mm × 2 页</span>
      <span v-for="warn in spec.warnings" :key="warn" class="warn-chip">{{ warn }}</span>
    </div>

    <div class="sheet-grid">
      <section class="sheet">
        <div class="sheet-head">
          <span>第 1 页 · 正面</span>
          <button class="btn btn-sm" @click="downloadPng(0)">PNG</button>
        </div>
        <canvas ref="front" class="sheet-canvas" />
      </section>
      <section class="sheet">
        <div class="sheet-head">
          <span>第 2 页 · 背面</span>
          <button class="btn btn-sm" @click="downloadPng(1)">PNG</button>
        </div>
        <canvas ref="back" class="sheet-canvas" />
      </section>
    </div>

    <p class="sheet-note muted small">
      答题卡按本试卷实际题量与题型生成，与试卷题目一一对应；打印请选择 A3 与「实际大小 100%」，
      不要缩放。图形与题目内容不印在答题卡上，仅含填涂区与作答区。
    </p>
  </div>
</template>

<style scoped>
.sheet-page {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.sheet-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}

.title-group {
  display: flex;
  align-items: center;
  gap: 12px;
}

.title-group .page-title {
  margin: 0;
  font-size: 19px;
}

.controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px 14px;
}

.field {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--c-muted, #646a73);
}

.field select {
  border: 1px solid #d0d3d9;
  border-radius: 6px;
  padding: 5px 8px;
  font: inherit;
  background: #fff;
}

.sheet-meta {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.warn-chip {
  font-size: 12px;
  color: #b45309;
  background: #fff7ed;
  border: 1px solid #fed7aa;
  border-radius: 999px;
  padding: 2px 10px;
}

.sheet-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 22px;
  align-items: start;
}

@media (max-width: 960px) {
  .sheet-grid { grid-template-columns: 1fr; }
}

.sheet {
  background: #fff;
  border: 1px solid var(--c-line, #e5e6eb);
  border-radius: 8px;
  box-shadow: 0 4px 18px rgba(0, 0, 0, 0.07);
  padding: 10px;
}

.sheet-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--c-muted, #646a73);
  margin-bottom: 8px;
}

.sheet-canvas {
  display: block;
  width: 100%;
  height: auto;
  background: #fff;
}

.error-box {
  color: #b23c26;
  background: #fdf3f1;
  border: 1px solid #f3d5cd;
  border-radius: 6px;
  padding: 8px 12px;
  margin: 0;
  font-size: 13px;
}

.notice-box {
  color: #1d4ed8;
  background: #eff4ff;
  border: 1px solid #d6e4ff;
  border-radius: 6px;
  padding: 8px 12px;
  margin: 0;
  font-size: 13px;
}

.sheet-note {
  margin: 4px 0 0;
}

@media print {
  @page { size: A3 portrait; margin: 0; }
  .sheet-toolbar,
  .sheet-meta,
  .sheet-head,
  .sheet-note,
  .loading,
  .notice-box,
  .error-box { display: none !important; }
  .sheet-page { gap: 0; }
  .sheet-grid { display: block; }
  .sheet {
    border: 0;
    box-shadow: none;
    padding: 0;
    break-after: page;
    page-break-after: always;
  }
  .sheet:last-child { break-after: auto; page-break-after: auto; }
  /* 画布按 A3 实际毫米尺寸铺满整页 */
  .sheet-canvas { width: 297mm; height: 420mm; }
}
</style>
