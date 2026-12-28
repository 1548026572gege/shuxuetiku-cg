<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { PageResult, WrongQuestionItem } from '../api/types'
import MathText from '../components/MathText.vue'
import { MASTERY_LEVELS, masteryLabel } from '../constants'

const data = ref<PageResult<WrongQuestionItem>>({ items: [], total: 0, page: 1, page_size: 20 })
const loading = ref(true)
const error = ref('')
const activeMastery = ref<number | undefined>(undefined)
const dueOnly = ref(false)
const busyId = ref<number | null>(null)
// 错因就地编辑：一次只编辑一条
const editingId = ref<number | null>(null)
const reasonDraft = ref('')

function masteryChipClass(mastery: number): string {
  if (mastery === 2) return 'chip-green'
  if (mastery === 1) return 'chip-accent'
  return 'chip-red'
}

function reviewText(item: WrongQuestionItem): string {
  if (item.mastery === 2) return '四个复习阶段已完成'
  const stage = `复习 ${item.review_stage}/4`
  if (item.due) return `${stage} · 到期该复习了`
  return item.next_review_at ? `${stage} · 下次 ${item.next_review_at.slice(0, 10)}` : stage
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    data.value = await api.listWrongQuestions({
      mastery: activeMastery.value,
      due_only: dueOnly.value || undefined,
      page_size: 50,
    })
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function switchTab(mastery: number | undefined, due = false) {
  activeMastery.value = mastery
  dueOnly.value = due
  await load()
}

async function toggleMastery(item: WrongQuestionItem) {
  busyId.value = item.id
  try {
    const updated = await api.updateWrongQuestion(item.id, { mastery: item.mastery === 2 ? 0 : 2 })
    item.mastery = updated.mastery
    item.review_stage = updated.review_stage
    item.next_review_at = updated.next_review_at
    item.due = updated.due
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    busyId.value = null
  }
}

async function retry(item: WrongQuestionItem) {
  busyId.value = item.id
  try {
    const updated = await api.updateWrongQuestion(item.id, { retry: true })
    item.retry_count = updated.retry_count
    item.last_answered_at = updated.last_answered_at
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    busyId.value = null
  }
}

async function remove(item: WrongQuestionItem) {
  busyId.value = item.id
  try {
    await api.removeWrongQuestion(item.id)
    data.value.items = data.value.items.filter((record) => record.id !== item.id)
    data.value.total -= 1
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    busyId.value = null
  }
}

function startEditReason(item: WrongQuestionItem) {
  editingId.value = item.id
  reasonDraft.value = item.reason ?? ''
}

function cancelEditReason() {
  editingId.value = null
  reasonDraft.value = ''
}

async function saveReason(item: WrongQuestionItem) {
  busyId.value = item.id
  try {
    const updated = await api.updateWrongQuestion(item.id, { reason: reasonDraft.value.trim() })
    item.reason = updated.reason
    editingId.value = null
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    busyId.value = null
  }
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">错题本</h1>
        <p class="page-subtitle">做错 → 自动收录 → 标注错因 → 按 1/3/7/15 天间隔复习 → 四次答对后归档</p>
      </div>
      <span class="muted small">共 {{ data.total }} 道错题</span>
    </div>

    <div class="tabs">
      <button class="tab" :class="{ active: activeMastery === undefined && !dueOnly }" @click="switchTab(undefined)">
        全部
      </button>
      <button class="tab" :class="{ active: dueOnly }" @click="switchTab(undefined, true)">到期复习</button>
      <button
        v-for="level in MASTERY_LEVELS"
        :key="level.value"
        class="tab"
        :class="{ active: activeMastery === level.value }"
        @click="switchTab(level.value)"
      >
        {{ level.label }}
      </button>
    </div>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载错题…</p>

    <div v-else-if="data.items.length" class="wrong-list">
      <article v-for="item in data.items" :key="item.id" class="wrong-card card">
        <div class="row wrap gap-8">
          <span class="chip" :class="masteryChipClass(item.mastery)">{{ masteryLabel(item.mastery) }}</span>
          <span v-if="item.reason" class="chip chip-accent">{{ item.reason }}</span>
          <span class="chip">{{ item.question.origin }}</span>
          <span class="chip">{{ item.question.difficulty_label }}</span>
          <span class="spacer" />
          <span class="muted small" :class="{ 'due-text': item.due }">{{ reviewText(item) }}</span>
          <span class="muted small">重做 {{ item.retry_count }} 次</span>
        </div>

        <RouterLink class="wrong-stem" :to="`/questions/${item.question_id}`">
          <MathText :text="item.question.stem" />
        </RouterLink>

        <div v-if="editingId === item.id" class="reason-editor">
          <input
            v-model="reasonDraft"
            class="input"
            type="text"
            maxlength="100"
            placeholder="例如：复数模计算失误"
            @keyup.enter="saveReason(item)"
          />
          <button class="btn btn-sm btn-primary" type="button" :disabled="busyId === item.id" @click="saveReason(item)">
            保存错因
          </button>
          <button class="btn btn-sm btn-ghost" type="button" @click="cancelEditReason">取消</button>
        </div>

        <div class="row wrap gap-8 wrong-actions">
          <RouterLink class="btn btn-sm btn-primary" :to="`/questions/${item.question_id}?mode=review`">
            重做并自动判分
          </RouterLink>
          <button class="btn btn-sm" :disabled="busyId === item.id" @click="startEditReason(item)">
            {{ item.reason ? '编辑错因' : '标注错因' }}
          </button>
          <button class="btn btn-sm" :disabled="busyId === item.id" @click="retry(item)">标记重做一次</button>
          <button class="btn btn-sm" :disabled="busyId === item.id" @click="toggleMastery(item)">
            {{ item.mastery === 2 ? '标记为未掌握' : '标记为已掌握' }}
          </button>
          <span class="spacer" />
          <button class="btn btn-sm btn-ghost" :disabled="busyId === item.id" @click="remove(item)">移出错题本</button>
        </div>
      </article>
    </div>

    <p v-else class="empty empty-card card">
      错题本还是空的。在题目详情页点击“加入错题本”，或在做题判错后自动收录。
    </p>
  </div>
</template>

<style scoped>
.tabs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 18px;
}

.tab {
  padding: 7px 16px;
  border-radius: 999px;
  border: 1px solid var(--c-line-strong);
  background: var(--c-surface);
  font-size: 13.5px;
  color: var(--c-ink-soft);
  transition: all 0.16s ease;
}

.tab:hover {
  border-color: var(--c-primary);
  color: var(--c-primary);
}

.tab.active {
  background: var(--c-primary);
  border-color: var(--c-primary);
  color: #fff;
}

.wrong-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.wrong-card {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.wrong-stem {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  font-size: 15px;
  line-height: 1.8;
}

.wrong-stem:hover {
  color: var(--c-primary);
}

.wrong-actions {
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
}

.reason-editor {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}

.reason-editor .input {
  flex: 1;
  min-width: 200px;
}

.due-text {
  color: #b23c26;
  font-weight: 600;
}

.empty-card {
  padding: 56px 24px;
}
</style>
