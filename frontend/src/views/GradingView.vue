<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { api } from '../api'
import type { PageResult, PendingGradeItem } from '../api/types'
import MathText from '../components/MathText.vue'

const data = ref<PageResult<PendingGradeItem>>({ items: [], total: 0, page: 1, page_size: 20 })
const page = ref(1)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeError = ref(false)
const busyId = ref<number | null>(null)

// 每题的分数与评语草稿，按作答 id 存放
const drafts = reactive<Record<number, { score: string; comment: string }>>({})
// AI 批改建议的折叠状态
const aiOpen = reactive<Record<number, boolean>>({})

const totalPages = computed(() => Math.max(1, Math.ceil(data.value.total / data.value.page_size)))

function draftOf(item: PendingGradeItem): { score: string; comment: string } {
  if (!drafts[item.answer_id]) drafts[item.answer_id] = { score: '', comment: '' }
  return drafts[item.answer_id]
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await api.getPendingGrades({ page: page.value, page_size: 20 })
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function goPage(next: number) {
  page.value = next
  await load()
}

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

async function submit(item: PendingGradeItem) {
  if (busyId.value !== null) return
  const draft = draftOf(item)
  const score = Number(draft.score)
  if (draft.score.trim() === '' || Number.isNaN(score)) {
    showNotice('请先填写分数', true)
    return
  }
  if (score < 0 || score > item.max_score) {
    showNotice(`分数需在 0—${item.max_score} 之间`, true)
    return
  }

  busyId.value = item.answer_id
  try {
    const result = await api.gradeAnswer(item.answer_id, {
      score,
      comment: draft.comment.trim() || null,
    })
    data.value.items = data.value.items.filter((record) => record.answer_id !== item.answer_id)
    data.value.total -= 1
    delete drafts[item.answer_id]
    showNotice(`已批改：${item.question_code} 得 ${result.score} 分`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    busyId.value = null
  }
}

function formatTime(value: string): string {
  return value.replace('T', ' ').slice(0, 16)
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">教师批改</h1>
        <p class="page-subtitle">
          学生提交的解答题在这里排队，教师给分并写评语；得分率不足 60% 自动收录进该学生的错题本
        </p>
        <p class="muted small">演示环境：暂不区分教师角色，所有登录用户均可批改</p>
      </div>
      <span class="muted small">待批改 {{ data.total }} 条</span>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载待批改作答…</p>

    <template v-else-if="data.items.length">
      <div class="grade-list">
        <article v-for="item in data.items" :key="item.answer_id" class="grade-card card">
          <div class="row wrap gap-8">
            <span class="chip chip-accent">{{ item.type_label }}</span>
            <span class="chip">{{ item.question_code }}</span>
            <span class="chip">满分 {{ item.max_score }} 分</span>
            <span class="spacer" />
            <span class="muted small">{{ item.student_name }}</span>
            <span class="muted small">{{ formatTime(item.created_at) }}</span>
          </div>

          <RouterLink class="grade-stem" :to="`/questions/${item.question_id}`">
            <MathText :text="item.stem" />
          </RouterLink>

          <section class="answer-block">
            <h3 class="mini-title">学生作答</h3>
            <p v-if="item.user_answer" class="answer-text"><MathText :text="item.user_answer" /></p>
            <p v-else class="muted small">学生未填写作答内容</p>
          </section>

          <section v-if="item.ai_suggestion" class="ai-block">
            <button class="ai-toggle" type="button" @click="aiOpen[item.answer_id] = !aiOpen[item.answer_id]">
              {{ aiOpen[item.answer_id] ? '收起' : '展开' }} AI 批改建议
            </button>
            <div v-if="aiOpen[item.answer_id]" class="ai-content">
              <MathText :text="item.ai_suggestion" />
            </div>
          </section>

          <div class="grade-form">
            <div class="field score-field">
              <label class="field-label">分数</label>
              <input
                v-model="draftOf(item).score"
                class="input"
                type="number"
                min="0"
                :max="item.max_score"
                step="0.5"
                :placeholder="`0—${item.max_score}`"
              />
            </div>
            <div class="field comment-field">
              <label class="field-label">评语</label>
              <textarea
                v-model="draftOf(item).comment"
                rows="2"
                placeholder="指出扣分点与改进建议（选填）"
              ></textarea>
            </div>
            <button
              class="btn btn-primary"
              type="button"
              :disabled="busyId === item.answer_id"
              @click="submit(item)"
            >
              {{ busyId === item.answer_id ? '提交中…' : '提交批改' }}
            </button>
          </div>
        </article>
      </div>

      <nav v-if="totalPages > 1" class="pager">
        <button class="btn btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
        <span class="muted small">{{ page }} / {{ totalPages }}</span>
        <button class="btn btn-sm" :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
      </nav>
    </template>

    <p v-else class="empty empty-card card">
      暂无可批改的解答题。需要学生先在题目详情页提交解答题作答（含自评），作答才会进入待批改队列。
    </p>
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

.grade-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.grade-card {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.grade-stem {
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: 15px;
  line-height: 1.8;
}

.grade-stem:hover {
  color: var(--c-primary);
}

.mini-title {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
  margin-bottom: 6px;
}

.answer-block,
.ai-block {
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: #f7f9fb;
  border: 1px solid var(--c-line);
}

.answer-text {
  font-size: 14px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}

.ai-toggle {
  border: none;
  background: transparent;
  padding: 0;
  font-size: 13px;
  color: var(--c-primary);
}

.ai-toggle:hover {
  text-decoration: underline;
}

.ai-content {
  margin-top: 8px;
  font-size: 13.5px;
  line-height: 1.8;
  color: var(--c-ink-soft);
}

.grade-form {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
}

.score-field {
  width: 110px;
}

.comment-field {
  flex: 1;
  min-width: 220px;
}

.comment-field textarea {
  width: 100%;
  padding: 9px 12px;
  border: 1px solid var(--c-line-strong);
  border-radius: var(--radius-md);
  background: var(--c-surface);
  font-size: 14px;
  outline: none;
  resize: vertical;
}

.comment-field textarea:focus {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(31, 78, 121, 0.12);
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  margin-top: 22px;
}

.empty-card {
  padding: 56px 24px;
}
</style>
