<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { ImportBatch, ImportBatchDetail, ImportItem, PageResult } from '../api/types'

// 单次导入的文本上限，与后端保持一致
const MAX_BYTES = 2 * 1024 * 1024
const PAGE_SIZE = 20
const HISTORY_SIZE = 10

const QUESTION_TYPE_LABELS: Record<number, string> = {
  1: '单选题',
  2: '多选题',
  3: '填空题',
  4: '解答题',
  5: '证明题',
  6: '应用题',
}

const STATUS_LABELS: Record<string, string> = {
  pending: '待确认',
  imported: '已入库',
  skipped: '已跳过',
  error: '解析失败',
}

// 上传卡片
const filename = ref('pasted.tex')
const content = ref('')

// 当前批次预览
const current = ref<ImportBatchDetail | null>(null)
const parsing = ref(false)
const busy = ref(false)

// 历史批次
const history = ref<PageResult<ImportBatch>>({ items: [], total: 0, page: 1, page_size: HISTORY_SIZE })
const historyPage = ref(1)
const loadingHistory = ref(true)
const loadingDetail = ref(false)

const notice = ref('')
const noticeError = ref(false)

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

function byteLength(text: string): number {
  return new TextEncoder().encode(text).length
}

// 只有还没入库、也没跳过的解析成功条目才需要确认
const canCommit = computed(() => {
  const batch = current.value
  if (!batch || batch.status === 'committed') return false
  return batch.parsed > batch.imported + batch.skipped
})

const historyPages = computed(() => Math.max(1, Math.ceil(history.value.total / HISTORY_SIZE)))
const detailPages = computed(() => {
  const batch = current.value
  if (!batch) return 1
  return Math.max(1, Math.ceil(batch.item_total / batch.page_size))
})

function typeLabel(type: number): string {
  return QUESTION_TYPE_LABELS[type] ?? `题型 ${type}`
}

function statusLabel(status: string): string {
  return STATUS_LABELS[status] ?? status
}

// 提示列：失败与跳过显示原因，其余显示状态
function hintText(item: ImportItem): string {
  if (item.status === 'pending') return item.message || '—'
  return item.message || statusLabel(item.status)
}

function seqText(index: number): number {
  const batch = current.value
  if (!batch) return index + 1
  return (batch.page - 1) * batch.page_size + index + 1
}

function formatTime(value: string): string {
  return value.replace('T', ' ').slice(0, 16)
}

async function loadHistory(page = historyPage.value) {
  loadingHistory.value = true
  try {
    history.value = await api.listImports({ page, page_size: HISTORY_SIZE })
    historyPage.value = page
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    loadingHistory.value = false
  }
}

async function openBatch(batch: ImportBatch, page = 1) {
  loadingDetail.value = true
  try {
    current.value = await api.getImport(batch.id, { page, page_size: PAGE_SIZE })
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    loadingDetail.value = false
  }
}

async function parseNow() {
  if (parsing.value) return
  if (!content.value.trim()) {
    showNotice('请先粘贴 LaTeX 文本', true)
    return
  }
  if (byteLength(content.value) > MAX_BYTES) {
    showNotice('文本超过 2MB 上限，请拆分后分批导入', true)
    return
  }
  parsing.value = true
  try {
    const detail = await api.createImport({
      filename: filename.value.trim() || 'pasted.tex',
      content: content.value,
    })
    current.value = detail
    showNotice(
      `解析完成：共 ${detail.total} 条，成功 ${detail.parsed} 条，失败 ${detail.failed} 条；确认后才会写入题库`,
    )
    await loadHistory(1)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    parsing.value = false
  }
}

async function goDetailPage(page: number) {
  if (!current.value) return
  await openBatch(current.value, page)
}

async function commitBatch() {
  const batch = current.value
  if (!batch || busy.value) return
  if (!window.confirm(`确认把批次 #${batch.id} 的待确认条目写入题库？题号冲突的条目会跳过。`)) return
  busy.value = true
  try {
    const result = await api.commitImport(batch.id)
    current.value = await api.getImport(batch.id, { page: batch.page, page_size: batch.page_size })
    await loadHistory(historyPage.value)
    const detail = result.errors.length ? `（${result.errors.slice(0, 3).join('；')}）` : ''
    showNotice(
      `导入完成：新增 ${result.imported} 道，跳过 ${result.skipped} 道${detail}`,
      result.imported === 0,
    )
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    busy.value = false
  }
}

async function removeBatch(batch: ImportBatch) {
  if (busy.value) return
  if (!window.confirm(`确认删除批次「${batch.filename}」及其草稿条目？已入库的题目不受影响。`)) return
  busy.value = true
  try {
    await api.deleteImport(batch.id)
    if (current.value?.id === batch.id) current.value = null
    await loadHistory(historyPage.value)
    showNotice(`已删除批次：${batch.filename}`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    busy.value = false
  }
}

function resetUpload() {
  filename.value = 'pasted.tex'
  content.value = ''
}

onMounted(loadHistory)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">题目导入</h1>
        <p class="page-subtitle">
          粘贴 LaTeX 试卷文本 → 解析成题目草稿 → 预览确认后写入题库；草稿批次可回看与删除
        </p>
        <p class="muted small">解析结果先落为草稿，不直接入库；确认时题号冲突的条目自动跳过</p>
      </div>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <div class="import-layout">
      <article class="card card-pad upload-card">
        <h2 class="card-title">上传 LaTeX 文本</h2>

        <div class="field">
          <label class="field-label">文件名（可选）</label>
          <input v-model="filename" class="input" type="text" maxlength="255" placeholder="pasted.tex" />
        </div>

        <div class="field">
          <label class="field-label">LaTeX 文本</label>
          <textarea
            v-model="content"
            class="code-input"
            rows="16"
            placeholder="把 .tex 文件内容整段粘贴到这里，例如：&#10;\chapter{2024年新高考Ⅰ卷}&#10;\section{单选题}&#10;\begin{problem} ... \end{problem}"
          ></textarea>
        </div>

        <p class="muted small">仅支持文本：zip 请本地解压后把 .tex 内容粘贴过来；单次 ≤ 2MB。</p>

        <div class="row gap-8">
          <button class="btn btn-primary" type="button" :disabled="parsing" @click="parseNow">
            {{ parsing ? '解析中…' : '解析并预览' }}
          </button>
          <button class="btn btn-ghost" type="button" :disabled="parsing" @click="resetUpload">清空</button>
        </div>

        <p class="muted small">
          支持两种写法：<code>problem / answer / solution</code> 环境（可带 <code>\choices</code> 选项）与
          <code>parthead / qn</code> 题号标记（配「参考答案」章节）。
        </p>
      </article>

      <article v-if="current" class="card card-pad preview-card">
        <div class="section-head compact">
          <h2 class="card-title">批次 #{{ current.id }} · {{ current.filename }}</h2>
          <span class="chip" :class="current.status === 'committed' ? 'chip-green' : 'chip-primary'">
            {{ current.status === 'committed' ? '已确认' : '草稿' }}
          </span>
        </div>

        <div class="stat-line">
          <span>共 <strong>{{ current.total }}</strong> 条</span>
          <span>解析成功 <strong>{{ current.parsed }}</strong></span>
          <span>失败 <strong>{{ current.failed }}</strong></span>
          <span>已导入 <strong>{{ current.imported }}</strong></span>
          <span>已跳过 <strong>{{ current.skipped }}</strong></span>
        </div>

        <p v-if="loadingDetail" class="loading">正在加载批次条目…</p>
        <div v-else-if="current.items.length" class="table-scroll">
          <table class="data-table">
            <thead>
              <tr>
                <th>序号</th>
                <th>题号</th>
                <th>题型</th>
                <th>题干摘要</th>
                <th>答案</th>
                <th>解析</th>
                <th>提示信息</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(item, index) in current.items" :key="item.id">
                <td class="muted">{{ seqText(index) }}</td>
                <td class="code-cell">{{ item.code || '—' }}</td>
                <td>{{ typeLabel(item.question_type) }}</td>
                <td class="stem-cell">{{ item.stem || '—' }}</td>
                <td>
                  <span :class="item.has_answer ? 'flag-yes' : 'flag-no'">{{ item.has_answer ? '有' : '无' }}</span>
                </td>
                <td>
                  <span :class="item.has_analysis ? 'flag-yes' : 'flag-no'">{{ item.has_analysis ? '有' : '无' }}</span>
                </td>
                <td class="hint-cell">
                  <span
                    v-if="item.status !== 'pending'"
                    class="chip chip-sm"
                    :class="item.status === 'imported' ? 'chip-green' : item.status === 'skipped' ? 'chip-accent' : 'chip-red'"
                  >
                    {{ statusLabel(item.status) }}
                  </span>
                  <span class="muted small">{{ hintText(item) }}</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-else class="empty">该批次没有条目</p>

        <nav v-if="detailPages > 1" class="pager">
          <button class="btn btn-sm" :disabled="current.page <= 1" @click="goDetailPage(current.page - 1)">
            上一页
          </button>
          <span class="muted small">{{ current.page }} / {{ detailPages }}</span>
          <button class="btn btn-sm" :disabled="current.page >= detailPages" @click="goDetailPage(current.page + 1)">
            下一页
          </button>
        </nav>

        <div class="preview-foot">
          <div class="row gap-8">
            <button class="btn btn-primary" type="button" :disabled="busy || !canCommit" @click="commitBatch">
              {{ busy ? '处理中…' : '确认导入' }}
            </button>
            <button class="btn" type="button" :disabled="busy" @click="removeBatch(current)">放弃本批</button>
          </div>
          <span class="muted small">确认只写入待确认条目；已入库的题目不会再改动。</span>
        </div>
      </article>

      <article v-else class="card card-pad empty preview-card">
        粘贴 LaTeX 文本后点击「解析并预览」，这里会显示解析统计与逐题预览。
      </article>
    </div>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">历史批次</h2>
        <span class="muted small">共 {{ history.total }} 个批次，按创建时间倒序</span>
      </div>

      <p v-if="loadingHistory" class="loading">正在加载历史批次…</p>
      <div v-else-if="history.items.length" class="card table-card">
        <table class="data-table">
          <thead>
            <tr>
              <th>文件名</th>
              <th>创建时间</th>
              <th>总数</th>
              <th>已导入 / 跳过</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="batch in history.items" :key="batch.id">
              <td>{{ batch.filename }}</td>
              <td class="muted">{{ formatTime(batch.created_at) }}</td>
              <td>{{ batch.total }}</td>
              <td>{{ batch.imported }} / {{ batch.skipped }}</td>
              <td>
                <span class="chip chip-sm" :class="batch.status === 'committed' ? 'chip-green' : 'chip-primary'">
                  {{ batch.status === 'committed' ? '已确认' : '草稿' }}
                </span>
              </td>
              <td>
                <div class="row gap-6 action-cell">
                  <button class="btn btn-sm" type="button" @click="openBatch(batch, 1)">查看</button>
                  <button class="btn btn-sm" type="button" :disabled="busy" @click="removeBatch(batch)">删除</button>
                </div>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="empty empty-card card">还没有导入批次。粘贴一段 LaTeX 文本试试。</p>

      <nav v-if="historyPages > 1" class="pager">
        <button class="btn btn-sm" :disabled="historyPage <= 1" @click="loadHistory(historyPage - 1)">上一页</button>
        <span class="muted small">{{ historyPage }} / {{ historyPages }}</span>
        <button class="btn btn-sm" :disabled="historyPage >= historyPages" @click="loadHistory(historyPage + 1)">
          下一页
        </button>
      </nav>
    </section>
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

.import-layout {
  display: grid;
  grid-template-columns: minmax(300px, 380px) 1fr;
  gap: 14px;
  align-items: start;
}

.upload-card,
.preview-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.card-title {
  font-family: var(--font-serif);
  font-size: 16px;
  letter-spacing: 0.02em;
}

.section-head.compact {
  margin-bottom: 0;
}

.code-input {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--c-line-strong);
  border-radius: var(--radius-md);
  background: var(--c-surface);
  font-family: var(--font-mono);
  font-size: 12.5px;
  line-height: 1.7;
  resize: vertical;
  outline: none;
}

.code-input:focus {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(31, 78, 121, 0.12);
}

.upload-card code {
  font-family: var(--font-mono);
  font-size: 12px;
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  background: #eef1f5;
  color: var(--c-ink);
}

.stat-line {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 18px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: #f7f9fb;
  border: 1px solid var(--c-line);
  font-size: 13.5px;
  color: var(--c-ink-soft);
}

.stat-line strong {
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.table-scroll {
  overflow-x: auto;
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
  padding: 10px 14px;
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
  color: var(--c-ink-soft);
  white-space: nowrap;
}

.stem-cell {
  min-width: 260px;
  max-width: 420px;
  line-height: 1.7;
  color: var(--c-ink-soft);
}

.hint-cell {
  min-width: 160px;
}

.hint-cell .chip-sm {
  margin-right: 6px;
}

.flag-yes {
  color: var(--c-green);
}

.flag-no {
  color: var(--c-muted);
}

.preview-foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
}

.action-cell {
  flex-wrap: nowrap;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-top: 16px;
}

.empty-card {
  padding: 44px 24px;
}

@media (max-width: 960px) {
  .import-layout {
    grid-template-columns: 1fr;
  }
}
</style>
