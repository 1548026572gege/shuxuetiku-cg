<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { AssignmentItem } from '../api/types'

const assignments = ref<AssignmentItem[]>([])
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeError = ref(false)

// 标记完成弹窗：note 备注、duration 用时（分钟）
const modalId = ref<number | null>(null)
const note = ref('')
// 输入框是 type="number"，Vue 会把 v-model 值转成数字，这里允许两种类型
const duration = ref<string | number>('')
const submitting = ref(false)

const modalItem = () => assignments.value.find((item) => item.id === modalId.value) ?? null

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    assignments.value = await api.getAssignments()
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

function openModal(item: AssignmentItem) {
  modalId.value = item.id
  note.value = ''
  duration.value = ''
}

function closeModal() {
  if (submitting.value) return
  modalId.value = null
}

function openPaper(paperId: number | null) {
  if (paperId === null) return
  window.open(`/papers/custom/${paperId}/print`, '_blank', 'noopener')
}

async function submit() {
  const item = modalItem()
  if (!item || submitting.value) return
  const rawDuration = String(duration.value ?? '').trim()
  const minutes = rawDuration === '' ? null : Number(rawDuration)
  if (minutes !== null && (Number.isNaN(minutes) || minutes < 0 || minutes > 600)) {
    showNotice('用时应为 0—600 分钟', true)
    return
  }
  submitting.value = true
  try {
    await api.submitAssignment(item.id, { note: note.value.trim() || null, duration: minutes })
    modalId.value = null
    await load()
    showNotice(`已标记完成：${item.title}`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    submitting.value = false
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
        <h1 class="page-title">我的作业</h1>
        <p class="page-subtitle">所在班级与我创建的班级的作业都在这里，做完点「标记完成」即可回报给老师</p>
        <p class="muted small">演示环境不区分角色：同一账号既可能是老师也可能是学生</p>
      </div>
      <span class="muted small">共 {{ assignments.length }} 份作业</span>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载作业…</p>

    <template v-else-if="assignments.length">
      <div class="assignment-list">
        <article v-for="item in assignments" :key="item.id" class="assignment-card card">
          <div class="row wrap gap-8">
            <strong class="assignment-title">{{ item.title }}</strong>
            <RouterLink class="chip chip-primary" :to="`/classes/${item.class_id}`">
              {{ item.class_name }}
            </RouterLink>
            <span class="chip">{{ item.question_count }} 题 · {{ item.total_score }} 分</span>
            <span class="chip">{{ item.due_at ? `截止 ${formatTime(item.due_at)}` : '不限截止' }}</span>
            <span class="spacer" />
            <span v-if="item.my_status === 'done'" class="chip chip-green">
              已完成{{ item.my_submitted_at ? ` · ${formatTime(item.my_submitted_at)}` : '' }}
            </span>
            <span v-else class="chip chip-red">未完成</span>
          </div>

          <p class="muted small">试卷：{{ item.paper_title }}</p>

          <div class="row wrap gap-8 card-foot">
            <span class="muted small">班级完成进度 {{ item.done_count }}/{{ item.member_count }}</span>
            <span class="spacer" />
            <!-- 真题卷作业直接进在线整卷作答；自建试卷作业仍看打印版试卷 -->
            <RouterLink
              v-if="item.kind === 'real'"
              class="btn btn-sm"
              :to="`/exams/run?year=${item.real_year}&paper=${encodeURIComponent(item.real_paper ?? '')}`"
            >去作答</RouterLink>
            <button v-else class="btn btn-sm" type="button" @click="openPaper(item.paper_id)">查看试卷</button>
            <button class="btn btn-sm btn-primary" type="button" @click="openModal(item)">
              {{ item.my_status === 'done' ? '更新完成信息' : '标记完成' }}
            </button>
          </div>
        </article>
      </div>
    </template>

    <p v-else class="empty empty-card card">
      暂无作业。先到「班级作业」建班或凭邀请码加入班级，老师布置作业后会出现在这里。
    </p>

    <div v-if="modalId !== null" class="modal-mask" @click.self="closeModal">
      <div class="modal card">
        <h2 class="modal-title">标记完成</h2>
        <p class="muted small">{{ modalItem()?.title }} · {{ modalItem()?.class_name }}</p>
        <div class="field">
          <label class="field-label">用时（分钟，选填）</label>
          <input v-model="duration" class="input" type="number" min="0" max="600" placeholder="例如：40" />
        </div>
        <div class="field">
          <label class="field-label">备注（选填）</label>
          <textarea v-model="note" rows="3" maxlength="255" placeholder="例如：第 3 题第二问没想出思路"></textarea>
        </div>
        <div class="row gap-8 modal-foot">
          <span class="spacer" />
          <button class="btn btn-sm" type="button" :disabled="submitting" @click="closeModal">取消</button>
          <button class="btn btn-sm btn-primary" type="button" :disabled="submitting" @click="submit">
            {{ submitting ? '提交中…' : '提交' }}
          </button>
        </div>
      </div>
    </div>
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

.assignment-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.assignment-card {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.assignment-title {
  font-family: var(--font-serif);
  font-size: 17px;
  font-weight: 600;
}

.card-foot {
  padding-top: 10px;
  border-top: 1px dashed var(--c-line);
}

.empty-card {
  padding: 56px 24px;
}

.modal-mask {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgba(27, 36, 48, 0.42);
}

.modal {
  width: 100%;
  max-width: 420px;
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.modal-title {
  font-size: 18px;
}

.modal textarea {
  width: 100%;
  padding: 9px 12px;
  border: 1px solid var(--c-line-strong);
  border-radius: var(--radius-md);
  background: var(--c-surface);
  font-size: 14px;
  outline: none;
  resize: vertical;
}

.modal textarea:focus {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(31, 78, 121, 0.12);
}

.modal-foot {
  margin-top: 4px;
}
</style>
