<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import type { AssignmentDetail, AssignmentItem, ClassDetail, PaperSummary } from '../api/types'

const route = useRoute()
const classId = Number(route.params.id)

const detail = ref<ClassDetail | null>(null)
const papers = ref<PaperSummary[]>([])
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeError = ref(false)

// 展开的作业名单与已拉取到的提交详情
const openIds = ref<number[]>([])
const rosters = reactive<Record<number, AssignmentDetail>>({})
const rosterLoading = ref<number | null>(null)

// 布置作业表单
const paperId = ref('')
const title = ref('')
const dueAt = ref('')
const creating = ref(false)
// 作业类型：自建试卷 / 真题卷（在线整卷作答），真题卷的年份与卷别从题库筛选项取值
const assignKind = ref<'custom' | 'real'>('custom')
const realYear = ref('')
const realPaper = ref('')
const yearOptions = ref<number[]>([])
const paperOptions = ref<string[]>([])

const isOwner = computed(() => detail.value?.role === 'owner')

const members = computed(() => detail.value?.members ?? [])
const assignments = computed(() => detail.value?.assignments ?? [])

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    detail.value = await api.getClassDetail(classId)
    if (detail.value.role === 'owner' && !papers.value.length) {
      try {
        papers.value = await api.listPapers()
      } catch {
        papers.value = []
      }
    }
    if (detail.value.role === 'owner' && !yearOptions.value.length) {
      try {
        const filters = await api.getFilters()
        yearOptions.value = filters.years
        paperOptions.value = filters.papers
      } catch {
        yearOptions.value = []
        paperOptions.value = []
      }
    }
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function toggleRoster(item: AssignmentItem) {
  if (openIds.value.includes(item.id)) {
    openIds.value = openIds.value.filter((id) => id !== item.id)
    return
  }
  openIds.value = [...openIds.value, item.id]
  if (rosters[item.id]) return
  rosterLoading.value = item.id
  try {
    rosters[item.id] = await api.getAssignmentDetail(item.id)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    rosterLoading.value = null
  }
}

async function createAssignment() {
  if (creating.value) return
  if (assignKind.value === 'custom' && !paperId.value) {
    showNotice('请先选择一份试卷', true)
    return
  }
  if (assignKind.value === 'real' && (!realYear.value || !realPaper.value.trim())) {
    showNotice('请填写真题卷的年份与卷名', true)
    return
  }
  creating.value = true
  try {
    const created = await api.createAssignment(
      classId,
      assignKind.value === 'custom'
        ? {
            paper_id: Number(paperId.value),
            title: title.value.trim() || null,
            due_at: dueAt.value ? dueAt.value : null,
          }
        : {
            real_year: Number(realYear.value),
            real_paper: realPaper.value.trim(),
            title: title.value.trim() || null,
            due_at: dueAt.value ? dueAt.value : null,
          },
    )
    showNotice(`已布置作业：${created.title}`)
    title.value = ''
    dueAt.value = ''
    paperId.value = ''
    realYear.value = ''
    realPaper.value = ''
    await load()
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    creating.value = false
  }
}

function roleLabel(role: string): string {
  return role === 'owner' ? '老师' : '学生'
}

// 真题卷作业：去批改台按试卷筛选，或在整卷预览页看原卷
function gradingLink(item: AssignmentItem): string {
  return `/grading?paper=${encodeURIComponent(`${item.real_year}-${item.real_paper ?? ''}`)}`
}

function previewLink(item: AssignmentItem): string {
  return `/papers/real?year=${item.real_year}&paper=${encodeURIComponent(item.real_paper ?? '')}`
}

function formatTime(value: string): string {
  return value.replace('T', ' ').slice(0, 16)
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载班级详情…</p>

    <template v-else-if="detail">
      <div class="page-head">
        <div>
          <h1 class="page-title">{{ detail.name }}</h1>
          <p v-if="detail.description" class="page-subtitle">{{ detail.description }}</p>
          <div class="row wrap gap-8 meta">
            <span class="chip" :class="isOwner ? 'chip-primary' : 'chip-accent'">我是{{ roleLabel(detail.role) }}</span>
            <span class="chip">成员 {{ detail.member_count }}</span>
            <span class="chip">作业 {{ detail.assignment_count }}</span>
            <span v-if="detail.owner_name" class="chip">创建者 {{ detail.owner_name }}</span>
            <span v-if="detail.invite_code" class="chip chip-primary">邀请码 {{ detail.invite_code }}</span>
          </div>
        </div>
        <RouterLink class="btn btn-sm" to="/classes">返回班级列表</RouterLink>
      </div>

      <section v-if="isOwner" class="card card-pad assign-form">
        <h2 class="form-title">布置作业</h2>
        <div class="form-row">
          <div class="field kind-field">
            <label class="field-label">作业类型</label>
            <select v-model="assignKind" class="select">
              <option value="custom">自建试卷</option>
              <option value="real">真题卷</option>
            </select>
          </div>
          <div v-if="assignKind === 'custom'" class="field paper-field">
            <label class="field-label">选择试卷</label>
            <select v-model="paperId" class="select">
              <option value="">请选择我的试卷</option>
              <option v-for="paper in papers" :key="paper.id" :value="String(paper.id)">
                {{ paper.title }}（{{ paper.question_count }} 题 / {{ paper.total_score }} 分）
              </option>
            </select>
          </div>
          <template v-else>
            <div class="field year-field">
              <label class="field-label">年份</label>
              <input
                v-model="realYear"
                class="input"
                type="number"
                list="real-year-options"
                placeholder="如 2023"
              />
              <datalist id="real-year-options">
                <option v-for="year in yearOptions" :key="year" :value="year"></option>
              </datalist>
            </div>
            <div class="field paper-field">
              <label class="field-label">卷别</label>
              <input
                v-model="realPaper"
                class="input"
                type="text"
                list="real-paper-options"
                placeholder="如 天津卷"
              />
              <datalist id="real-paper-options">
                <option v-for="paper in paperOptions" :key="paper" :value="paper"></option>
              </datalist>
            </div>
          </template>
          <div class="field">
            <label class="field-label">作业标题</label>
            <input v-model="title" class="input" type="text" maxlength="128" placeholder="留空则沿用试卷标题" />
          </div>
          <div class="field due-field">
            <label class="field-label">截止时间（选填）</label>
            <input v-model="dueAt" class="input" type="datetime-local" />
          </div>
          <button class="btn btn-primary" type="button" :disabled="creating" @click="createAssignment">
            {{ creating ? '布置中…' : '布置作业' }}
          </button>
        </div>
        <p v-if="assignKind === 'custom' && !papers.length" class="muted small">
          还没有自建试卷：先到「智能组卷」保存一份试卷，再回到这里布置作业
        </p>
        <p v-else-if="assignKind === 'real'" class="muted small">
          真题卷作业：学生从「我的作业」进入在线整卷作答，解答题交卷后进入教师批改队列
        </p>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">作业列表</h2>
          <span class="muted small">已完成 / 班级人数，展开可看每人完成情况</span>
        </div>

        <div v-if="assignments.length" class="assignment-list">
          <article v-for="item in assignments" :key="item.id" class="assignment-card card">
            <div class="row wrap gap-8">
              <strong class="assignment-title">{{ item.title }}</strong>
              <span class="chip">{{ item.kind === 'real' ? '真题卷' : '自建试卷' }}</span>
              <span class="chip chip-accent">已完成 {{ item.done_count }}/{{ item.member_count }}</span>
              <span class="chip">{{ item.question_count }} 题 · {{ item.total_score }} 分</span>
              <span class="chip">{{ item.due_at ? `截止 ${formatTime(item.due_at)}` : '不限截止' }}</span>
              <span v-if="item.pending_grading > 0" class="chip chip-red">
                待批改 {{ item.pending_grading }} 条
              </span>
              <span class="spacer" />
              <RouterLink
                v-if="item.kind === 'real'"
                class="btn btn-sm"
                :to="previewLink(item)"
                target="_blank"
              >整卷预览</RouterLink>
              <a
                v-else
                class="btn btn-sm"
                :href="`/papers/custom/${item.paper_id}/print`"
                target="_blank"
                rel="noopener"
              >查看试卷</a>
              <RouterLink
                v-if="item.pending_grading > 0"
                class="btn btn-sm btn-primary"
                :to="gradingLink(item)"
              >去批改</RouterLink>
              <button class="btn btn-sm" type="button" @click="toggleRoster(item)">
                {{ openIds.includes(item.id) ? '收起名单' : '展开名单' }}
              </button>
            </div>
            <p class="muted small">试卷：{{ item.paper_title }}</p>

            <div v-if="openIds.includes(item.id)" class="roster">
              <p v-if="rosterLoading === item.id && !rosters[item.id]" class="muted small">正在加载提交名单…</p>
              <template v-else-if="rosters[item.id]">
                <div class="roster-block">
                  <h3 class="mini-title">已完成（{{ rosters[item.id].submissions.length }}）</h3>
                  <ul v-if="rosters[item.id].submissions.length" class="roster-list">
                    <li v-for="row in rosters[item.id].submissions" :key="row.user_id ?? row.user_name">
                      <span class="roster-name">{{ row.user_name }}</span>
                      <span class="muted small">{{ formatTime(row.submitted_at) }}</span>
                      <span v-if="row.duration !== null" class="chip">用时 {{ row.duration }} 分钟</span>
                      <span v-if="row.note" class="muted small">备注：{{ row.note }}</span>
                    </li>
                  </ul>
                  <p v-else class="muted small">还没有人标记完成</p>
                </div>

                <div class="roster-block">
                  <h3 class="mini-title">未完成（{{ rosters[item.id].pending_members.length }}）</h3>
                  <ul v-if="rosters[item.id].pending_members.length" class="roster-list">
                    <li v-for="row in rosters[item.id].pending_members" :key="row.user_id">
                      <span class="roster-name">{{ row.name }}</span>
                      <span class="chip chip-red">未完成</span>
                      <span v-if="row.role === 'owner'" class="muted small">班级创建者</span>
                    </li>
                  </ul>
                  <p v-else class="muted small">全部成员已完成</p>
                </div>
              </template>
            </div>
          </article>
        </div>
        <p v-else class="empty empty-card card">还没有作业。{{ isOwner ? '用上方表单选一份试卷布置作业。' : '等老师布置作业后即可在这里查看。' }}</p>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">班级成员</h2>
          <span class="muted small">共 {{ members.length }} 人</span>
        </div>
        <div class="card member-card">
          <table class="member-table">
            <thead>
              <tr>
                <th>成员</th>
                <th>角色</th>
                <th>加入时间</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in members" :key="row.user_id">
                <td>{{ row.name }}</td>
                <td><span class="chip" :class="row.role === 'owner' ? 'chip-primary' : ''">{{ roleLabel(row.role) }}</span></td>
                <td class="muted small">{{ formatTime(row.joined_at) }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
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

.meta {
  margin-top: 10px;
}

.assign-form {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-title {
  font-size: 18px;
}

.form-row {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 10px;
}

.paper-field {
  flex: 2;
  min-width: 260px;
}

.kind-field {
  width: 140px;
}

.year-field {
  width: 130px;
}

.due-field {
  width: 200px;
}

.form-row .field:not(.paper-field):not(.due-field):not(.kind-field):not(.year-field) {
  flex: 1;
  min-width: 200px;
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

.roster {
  margin-top: 4px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  background: #f7f9fb;
  border: 1px solid var(--c-line);
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.mini-title {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
  margin-bottom: 6px;
}

.roster-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.roster-list li {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: 14px;
}

.roster-name {
  font-weight: 600;
}

.member-card {
  padding: 6px 20px;
  overflow-x: auto;
}

.member-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.member-table th,
.member-table td {
  padding: 10px 8px;
  text-align: left;
  border-bottom: 1px solid var(--c-line);
}

.member-table th {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
  font-weight: 500;
}

.member-table tbody tr:last-child td {
  border-bottom: none;
}

.empty-card {
  padding: 56px 24px;
}

@media (max-width: 760px) {
  .due-field {
    width: 100%;
  }
}
</style>
