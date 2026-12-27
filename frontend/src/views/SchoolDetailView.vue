<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import type { PageResult, QuestionBrief, SchoolDetail, SchoolImportResult } from '../api/types'

const route = useRoute()
const schoolId = Number(route.params.id)

const detail = ref<SchoolDetail | null>(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeError = ref(false)

// 本校题目列表
const pageSize = 10
const page = ref(1)
const result = ref<PageResult<QuestionBrief>>({ items: [], total: 0, page: 1, page_size: pageSize })
const listLoading = ref(false)

// 从主库导入：输入框批量填题号，逗号或换行分隔
const importText = ref('')
const importing = ref(false)
const importResult = ref<SchoolImportResult | null>(null)

const isOwner = computed(() => detail.value?.role === 'owner')
const totalPages = computed(() => Math.max(1, Math.ceil(result.value.total / pageSize)))

// 题型/难度分布横条按本校题量最大值缩放
const maxTypeCount = computed(() =>
  Math.max(1, ...(detail.value?.type_dist ?? []).map((item) => item.count)),
)
const maxDifficultyCount = computed(() =>
  Math.max(1, ...(detail.value?.difficulty_dist ?? []).map((item) => item.count)),
)

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    detail.value = await api.getSchoolDetail(schoolId)
    await loadQuestions()
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function loadQuestions() {
  listLoading.value = true
  try {
    result.value = await api.getSchoolQuestions(schoolId, { page: page.value, page_size: pageSize })
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    listLoading.value = false
  }
}

async function goPage(target: number) {
  if (target < 1 || target > totalPages.value) return
  page.value = target
  await loadQuestions()
}

// 题号解析：逗号、顿号、空格与换行都可作为分隔，非数字忽略，去重后最多 100 个
function parseQuestionIds(text: string): number[] {
  const ids = text
    .split(/[^0-9]+/)
    .filter((item) => item.trim())
    .map((item) => Number(item))
    .filter((item) => Number.isInteger(item) && item > 0)
  return [...new Set(ids)]
}

async function importQuestions() {
  if (importing.value) return
  const ids = parseQuestionIds(importText.value)
  if (!ids.length) {
    showNotice('请先填写要导入的题号', true)
    return
  }
  if (ids.length > 100) {
    showNotice('单次最多导入 100 道题，请分批提交', true)
    return
  }
  importing.value = true
  importResult.value = null
  try {
    const imported = await api.importToSchool(schoolId, ids)
    importResult.value = imported
    importText.value = ''
    page.value = 1
    await load()
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    importing.value = false
  }
}

async function removeQuestion(question: QuestionBrief) {
  if (!window.confirm(`确定从本校题库删除题目「${question.code}」吗？此操作不可恢复。`)) return
  try {
    await api.removeSchoolQuestion(schoolId, question.id)
    showNotice(`已删除校本题：${question.code}`)
    // 删掉当前页最后一条时回退一页
    if (result.value.items.length === 1 && page.value > 1) page.value -= 1
    await load()
  } catch (err) {
    showNotice((err as Error).message, true)
  }
}

function roleLabel(role: string): string {
  return role === 'owner' ? '管理员' : '成员'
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
    <p v-else-if="loading" class="loading">正在加载学校详情…</p>

    <template v-else-if="detail">
      <div class="page-head">
        <div>
          <h1 class="page-title">{{ detail.name }}</h1>
          <p class="page-subtitle">校本题库只对本校成员可见，公共题库仍对所有人开放</p>
          <div class="row wrap gap-8 meta">
            <span class="chip" :class="isOwner ? 'chip-primary' : 'chip-accent'">我是{{ roleLabel(detail.role) }}</span>
            <span class="chip">成员 {{ detail.member_count }}</span>
            <span class="chip">校本 {{ detail.question_count }} 题</span>
            <span v-if="detail.owner_name" class="chip">创建者 {{ detail.owner_name }}</span>
            <span v-if="detail.invite_code" class="chip chip-primary">邀请码 {{ detail.invite_code }}</span>
          </div>
        </div>
        <RouterLink class="btn btn-sm" to="/schools">返回学校列表</RouterLink>
      </div>

      <section class="stat-grid">
        <article class="card card-pad stat-card">
          <span class="stat-label">校本题目总数</span>
          <strong class="stat-value">{{ detail.question_count }}</strong>
          <span class="muted small">从公共题库复制而来，题号带「-S{{ detail.id }}」后缀</span>
        </article>
        <article class="card card-pad stat-card">
          <span class="stat-label">题型分布</span>
          <div v-if="detail.type_dist.length" class="bar-list">
            <div v-for="item in detail.type_dist" :key="item.question_type" class="bar-row">
              <span class="bar-name">{{ item.label }}</span>
              <span class="bar-track"><span class="bar-fill" :style="{ width: `${(item.count / maxTypeCount) * 100}%` }" /></span>
              <span class="bar-count">{{ item.count }}</span>
            </div>
          </div>
          <span v-else class="muted small">暂无校本题</span>
        </article>
        <article class="card card-pad stat-card">
          <span class="stat-label">难度分布</span>
          <div v-if="detail.difficulty_dist.length" class="bar-list">
            <div v-for="item in detail.difficulty_dist" :key="item.difficulty" class="bar-row">
              <span class="bar-name">{{ item.label }}</span>
              <span class="bar-track"><span class="bar-fill accent" :style="{ width: `${(item.count / maxDifficultyCount) * 100}%` }" /></span>
              <span class="bar-count">{{ item.count }}</span>
            </div>
          </div>
          <span v-else class="muted small">暂无校本题</span>
        </article>
      </section>

      <section v-if="isOwner" class="card card-pad import-card">
        <h2 class="form-title">从主库导入</h2>
        <div class="import-row">
          <textarea
            v-model="importText"
            class="input import-input"
            rows="4"
            placeholder="填写公共题库的题目 id，逗号或换行分隔，例如：16276, 16275"
          />
          <div class="import-side">
            <span class="muted small">单次最多 100 道；已导入过的题会跳过</span>
            <button class="btn btn-primary" type="button" :disabled="importing" @click="importQuestions">
              {{ importing ? '导入中…' : '导入本校' }}
            </button>
          </div>
        </div>
        <div v-if="importResult" class="import-result">
          <p class="small">
            本次导入 <strong>{{ importResult.imported }}</strong> 道，跳过
            <strong>{{ importResult.skipped }}</strong> 道
            <span v-if="importResult.ids.length">（新题 id：{{ importResult.ids.join('、') }}）</span>
          </p>
          <ul v-if="importResult.skipped_reasons.length" class="skip-list">
            <li v-for="item in importResult.skipped_reasons" :key="item.question_id">
              题 {{ item.question_id }}：{{ item.reason }}
            </li>
          </ul>
        </div>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">本校题目</h2>
          <span class="muted small">共 {{ result.total }} 道，按导入时间倒序</span>
        </div>

        <p v-if="listLoading" class="loading">正在加载题目…</p>
        <template v-else-if="result.items.length">
          <div class="card question-card">
            <table class="question-table">
              <thead>
                <tr>
                  <th>题号</th>
                  <th>题干</th>
                  <th>题型 / 难度</th>
                  <th class="op-col">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="item in result.items" :key="item.id">
                  <td class="code-cell">{{ item.code }}</td>
                  <td class="stem-cell">
                    <RouterLink :to="`/questions/${item.id}`">{{ item.stem }}</RouterLink>
                  </td>
                  <td class="muted small type-cell">{{ item.type_label }} · {{ item.difficulty_label }}</td>
                  <td class="op-col">
                    <RouterLink class="btn btn-sm" :to="`/questions/${item.id}`">查看</RouterLink>
                    <button
                      v-if="isOwner"
                      class="btn btn-sm btn-ghost"
                      type="button"
                      @click="removeQuestion(item)"
                    >删除</button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>

          <nav v-if="totalPages > 1" class="pager">
            <button class="btn btn-sm" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
            <span class="muted small">{{ page }} / {{ totalPages }}</span>
            <button class="btn btn-sm" :disabled="page >= totalPages" @click="goPage(page + 1)">下一页</button>
          </nav>
        </template>
        <p v-else class="empty empty-card card">
          本校题库还没有题目。{{ isOwner ? '用上方「从主库导入」填入公共题库的题号即可复制到本校。' : '等管理员导入后就这里可见。' }}
        </p>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">学校成员</h2>
          <span class="muted small">共 {{ detail.members.length }} 人</span>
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
              <tr v-for="row in detail.members" :key="row.user_id">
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

.stat-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 14px;
}

.stat-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.stat-label {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
}

.stat-value {
  font-family: var(--font-serif);
  font-size: 28px;
  line-height: 1.1;
  color: var(--c-primary);
}

.bar-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.bar-row {
  display: grid;
  grid-template-columns: 64px minmax(0, 1fr) 36px;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.bar-name {
  color: var(--c-ink-soft);
}

.bar-track {
  height: 8px;
  border-radius: 4px;
  background: var(--c-primary-soft);
  overflow: hidden;
}

.bar-fill {
  display: block;
  height: 100%;
  border-radius: 4px;
  background: var(--c-primary);
}

.bar-fill.accent {
  background: var(--c-accent);
}

.bar-count {
  text-align: right;
  color: var(--c-muted);
  font-family: var(--font-mono);
  font-size: 12px;
}

.import-card {
  margin-top: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.form-title {
  font-size: 18px;
}

.import-row {
  display: flex;
  gap: 12px;
  align-items: stretch;
}

.import-input {
  flex: 1;
  min-width: 0;
  resize: vertical;
  line-height: 1.7;
}

.import-side {
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  gap: 8px;
  align-items: flex-start;
}

.import-result {
  padding: 10px 14px;
  border-radius: var(--radius-md);
  background: #f7f9fb;
  border: 1px solid var(--c-line);
}

.skip-list {
  margin-top: 6px;
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 13px;
  color: var(--c-muted);
}

.question-card {
  padding: 6px 20px;
  overflow-x: auto;
}

.question-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.question-table th,
.question-table td {
  padding: 10px 8px;
  text-align: left;
  border-bottom: 1px solid var(--c-line);
  vertical-align: top;
}

.question-table th {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
  font-weight: 500;
}

.question-table tbody tr:last-child td {
  border-bottom: none;
}

.code-cell {
  font-family: var(--font-mono);
  font-size: 12.5px;
  color: var(--c-muted);
  white-space: nowrap;
}

.type-cell {
  white-space: nowrap;
}

.stem-cell a {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  color: var(--c-ink);
}

.stem-cell a:hover {
  color: var(--c-primary);
}

.op-col {
  white-space: nowrap;
  text-align: right;
}

.op-col .btn + .btn {
  margin-left: 6px;
}

.pager {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 12px;
  margin-top: 18px;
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
  .import-row {
    flex-direction: column;
  }
}
</style>
