<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import type { ExamDetail, ExamDetailItem } from '../api/types'
import MathText from '../components/MathText.vue'

const route = useRoute()
const recordId = Number(route.params.id)

const detail = ref<ExamDetail | null>(null)
const loading = ref(true)
const error = ref('')
// 参考答案与解析默认折叠，避免整页过长
const openRef = ref<Record<number, boolean>>({})

const items = computed(() => detail.value?.items ?? [])

const percent = computed(() => {
  const record = detail.value?.record
  if (!record || !record.total_score) return 0
  return Math.round(((record.score ?? 0) / record.total_score) * 100)
})

function formatDuration(seconds: number | null): string {
  if (!seconds) return '—'
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.round((seconds % 3600) / 60)
  return hours ? `${hours} 小时 ${minutes} 分钟` : `${minutes} 分钟`
}

function formatTime(value: string | null): string {
  if (!value) return ''
  return value.slice(0, 16).replace('T', ' ')
}

function statusText(item: ExamDetailItem): string {
  if (item.status === 'auto') return item.is_correct ? '正确' : '错误'
  if (item.status === 'graded') return '已批改'
  return '待批改'
}

function scoreText(item: ExamDetailItem): string {
  if (item.score === null) return '—'
  return `${item.score} / ${item.max_score}`
}

onMounted(async () => {
  try {
    detail.value = await api.getExamRecord(recordId)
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
        <h1 class="page-title">成绩详情</h1>
        <p class="page-subtitle">逐题对照作答原文、得分与教师评语</p>
      </div>
      <RouterLink class="btn" to="/exams">返回成绩列表</RouterLink>
    </div>

    <p v-if="loading" class="loading">正在加载成绩详情…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>

    <template v-else-if="detail">
      <section class="card card-pad summary">
        <div class="summary-main">
          <div class="summary-score">
            <strong>{{ detail.record.score ?? 0 }}</strong>
            <span class="muted"> / {{ detail.record.total_score ?? 0 }}</span>
          </div>
          <div>
            <h2 class="summary-title">{{ detail.record.year }} · {{ detail.record.paper }}</h2>
            <p class="muted small">
              交卷 {{ formatTime(detail.record.created_at) }} · 用时
              {{ formatDuration(detail.record.duration) }} · 得分率 {{ percent }}%
            </p>
          </div>
        </div>
        <div class="summary-chips">
          <span class="chip">客观题 {{ detail.correct_count }} / {{ detail.objective_count }} 正确</span>
          <span class="chip">已批改 {{ detail.graded_count }} 题</span>
          <span v-if="detail.pending_count" class="chip chip-warn">
            待批改 {{ detail.pending_count }} 题
          </span>
        </div>
      </section>

      <article v-for="(item, index) in items" :key="item.answer_id" class="card card-pad question-card">
        <header class="question-head">
          <div class="row wrap gap-8">
            <span class="seq">{{ index + 1 }}</span>
            <strong class="code">{{ item.code }}</strong>
            <span class="chip">{{ item.type_label }}</span>
            <span
              class="chip"
              :class="{
                'chip-green': item.status === 'graded' || item.is_correct === true,
                'chip-warn': item.status === 'pending',
              }"
            >
              {{ statusText(item) }}
            </span>
          </div>
          <span class="score" :class="{ pending: item.score === null }">{{ scoreText(item) }}</span>
        </header>

        <div class="block">
          <p class="block-label">题干</p>
          <div class="stem"><MathText :text="item.stem" /></div>
        </div>

        <div class="block answer-block">
          <p class="block-label">作答原文</p>
          <p v-if="item.user_answer" class="answer-text"><MathText :text="item.user_answer" /></p>
          <p v-else class="muted small">未作答</p>
          <div v-if="item.image_urls.length" class="answer-images">
            <a v-for="url in item.image_urls" :key="url" :href="url" target="_blank" rel="noopener">
              <img :src="url" alt="作答图片" />
            </a>
          </div>
        </div>

        <div v-if="item.status === 'graded'" class="block grade-block">
          <p class="block-label">
            教师评语
            <span class="muted small">
              {{ item.grader_name }} · {{ formatTime(item.reviewed_at) }}
            </span>
          </p>
          <p v-if="item.comment" class="comment"><MathText :text="item.comment" /></p>
          <p v-else class="muted small">未填写评语</p>
        </div>

        <div class="block">
          <button class="btn btn-sm" type="button" @click="openRef[item.answer_id] = !openRef[item.answer_id]">
            {{ openRef[item.answer_id] ? '收起' : '展开' }}参考答案与解析
          </button>
          <div v-if="openRef[item.answer_id]" class="ref-body">
            <p class="block-label">参考答案</p>
            <p class="ref-text"><MathText :text="item.standard_answer || '暂无参考答案'" /></p>
            <template v-if="item.analysis">
              <p class="block-label">解析</p>
              <p class="ref-text"><MathText :text="item.analysis" /></p>
            </template>
          </div>
        </div>
      </article>
    </template>
  </div>
</template>

<style scoped>
.summary {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  margin-bottom: 16px;
}

.summary-main {
  display: flex;
  align-items: center;
  gap: 16px;
}

.summary-score strong {
  font-size: 32px;
  color: var(--c-primary);
}

.summary-title {
  margin: 0 0 4px;
  font-size: 17px;
}

.summary-chips {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.question-card {
  margin-bottom: 14px;
}

.question-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 10px;
  border-bottom: 1px dashed var(--c-line);
}

.seq {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  border-radius: 50%;
  background: var(--c-primary);
  color: #fff;
  font-size: 13px;
}

.code {
  font-size: 14px;
}

.score {
  font-size: 16px;
  color: var(--c-green);
  white-space: nowrap;
}

.score.pending {
  color: var(--c-muted);
}

.block {
  margin-top: 12px;
}

.block-label {
  margin: 0 0 6px;
  font-size: 13px;
  color: var(--c-muted);
}

.stem,
.answer-text,
.ref-text,
.comment {
  margin: 0;
  line-height: 1.8;
}

.answer-block {
  padding: 10px 12px;
  border-radius: 8px;
  background: #f7f9fc;
}

.grade-block {
  padding: 10px 12px;
  border-radius: 8px;
  background: #f3f8f4;
}

.answer-images {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}

.answer-images img {
  max-width: 160px;
  border-radius: 6px;
  border: 1px solid var(--c-line);
}

.ref-body {
  margin-top: 10px;
  padding-top: 10px;
  border-top: 1px dashed var(--c-line);
}

.chip-warn {
  background: #fdf3e6;
  color: #a8651a;
}
</style>
