<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { AnswerHistoryItem } from '../api/types'
import MathText from '../components/MathText.vue'

const PAGE_SIZE = 10

const items = ref<AnswerHistoryItem[]>([])
const total = ref(0)
const page = ref(1)
const loading = ref(true)
const error = ref('')
// 每题展开标准答案与评语
const openAnswer = ref<Record<number, boolean>>({})

const totalPages = computed(() => Math.max(1, Math.ceil(total.value / PAGE_SIZE)))

function formatTime(value: string): string {
  return value.slice(0, 16).replace('T', ' ')
}

function formatDuration(seconds: number | null): string {
  if (!seconds) return '—'
  if (seconds < 60) return `${seconds} 秒`
  return `${Math.round(seconds / 60)} 分钟`
}

function modeLabel(mode: string): string {
  return { practice: '练习', exam: '整卷', review: '错题复习' }[mode] ?? mode
}

function statusText(item: AnswerHistoryItem): string {
  if (item.score !== null) return `得分 ${item.score} / ${item.max_score}`
  if (item.is_correct === true) return '正确'
  if (item.is_correct === false) return '错误'
  return '待批改'
}

function statusClass(item: AnswerHistoryItem): string {
  if (item.score !== null) return 'chip-green'
  if (item.is_correct === true) return 'chip-green'
  if (item.is_correct === false) return 'chip-warn'
  return ''
}

async function load(target = 1) {
  loading.value = true
  error.value = ''
  try {
    const data = await api.listAnswerHistory({ page: target, page_size: PAGE_SIZE })
    items.value = data.items
    total.value = data.total
    page.value = data.page
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

onMounted(() => load(1))
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">作答历史</h1>
        <p class="page-subtitle">最近的单题作答记录，含自己的答案、得分与教师评语</p>
      </div>
      <RouterLink class="btn" to="/plan">学习计划</RouterLink>
    </div>

    <p v-if="loading" class="loading">正在加载作答记录…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="!items.length" class="empty">还没有作答记录，去题库检索或智能推荐做几道题</p>

    <template v-else>
      <p class="muted small total-line">共 {{ total }} 条，最新在前</p>

      <article v-for="item in items" :key="item.id" class="card card-pad answer-card">
        <header class="answer-head">
          <div class="row wrap gap-8">
            <RouterLink class="code" :to="`/questions/${item.question_id}`">{{ item.question_code }}</RouterLink>
            <span class="chip">{{ item.type_label }}</span>
            <span class="chip">{{ modeLabel(item.mode) }}</span>
            <span class="chip" :class="statusClass(item)">{{ statusText(item) }}</span>
          </div>
          <span class="muted small">{{ formatTime(item.created_at) }} · 用时 {{ formatDuration(item.duration) }}</span>
        </header>

        <p class="stem"><MathText :text="item.stem" /></p>

        <div class="my-answer">
          <span class="label">我的作答</span>
          <p v-if="item.answer" class="answer-text"><MathText :text="item.answer" /></p>
          <p v-else class="muted small">未作答</p>
        </div>

        <div class="actions">
          <button
            class="btn btn-sm"
            type="button"
            @click="openAnswer[item.id] = !openAnswer[item.id]"
          >
            {{ openAnswer[item.id] ? '收起' : '展开' }}参考答案{{ item.comment ? '与评语' : '' }}
          </button>
        </div>

        <div v-if="openAnswer[item.id]" class="ref-body">
          <p class="label">参考答案</p>
          <p class="ref-text"><MathText :text="item.standard_answer || '暂无参考答案'" /></p>
          <template v-if="item.comment">
            <p class="label">教师评语</p>
            <p class="ref-text"><MathText :text="item.comment" /></p>
          </template>
        </div>
      </article>

      <nav v-if="totalPages > 1" class="pager">
        <button class="btn btn-sm" type="button" :disabled="page <= 1 || loading" @click="load(page - 1)">
          上一页
        </button>
        <span class="muted small">{{ page }} / {{ totalPages }}</span>
        <button
          class="btn btn-sm"
          type="button"
          :disabled="page >= totalPages || loading"
          @click="load(page + 1)"
        >
          下一页
        </button>
      </nav>
    </template>
  </div>
</template>

<style scoped>
.total-line {
  margin: 0 0 10px;
}

.answer-card {
  margin-bottom: 12px;
}

.answer-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding-bottom: 8px;
  border-bottom: 1px dashed var(--c-line);
}

.code {
  color: var(--c-primary);
  font-size: 14px;
}

.stem {
  margin: 10px 0;
  line-height: 1.75;
}

.my-answer {
  padding: 8px 12px;
  border-radius: 8px;
  background: #f7f9fc;
}

.label {
  display: block;
  margin: 0 0 4px;
  font-size: 12px;
  color: var(--c-muted);
}

.answer-text,
.ref-text {
  margin: 0;
  line-height: 1.75;
  white-space: pre-wrap;
}

.actions {
  margin-top: 10px;
}

.ref-body {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px dashed var(--c-line);
}

.ref-body .label:not(:first-child) {
  margin-top: 8px;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-top: 8px;
}

.chip-warn {
  background: #fdf3e6;
  color: #a8651a;
}
</style>
