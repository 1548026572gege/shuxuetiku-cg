<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { ExamRecord, StudentScoreItem } from '../api/types'

const students = ref<StudentScoreItem[]>([])
const records = ref<ExamRecord[]>([])
const activeId = ref<number | null>(null)
const loading = ref(true)
const loadingRecords = ref(false)
const error = ref('')

const active = computed(() => students.value.find((item) => item.user_id === activeId.value) ?? null)

function formatTime(value: string | null): string {
  if (!value) return '—'
  return value.slice(0, 16).replace('T', ' ')
}

async function selectStudent(item: StudentScoreItem) {
  activeId.value = item.user_id
  records.value = []
  loadingRecords.value = true
  try {
    records.value = await api.getStudentRecords(item.user_id)
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loadingRecords.value = false
  }
}

onMounted(async () => {
  try {
    students.value = await api.getGradingStudents()
    if (students.value.length) await selectStudent(students.value[0])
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
        <h1 class="page-title">学生成绩</h1>
        <p class="page-subtitle">按学生查看整卷成绩，点「查看详情」逐题对照作答与批改</p>
      </div>
      <RouterLink class="btn" to="/grading">返回阅卷台</RouterLink>
    </div>

    <p v-if="loading" class="loading">正在加载学生列表…</p>
    <p v-else-if="error && !students.length" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="!students.length" class="empty">还没有学生提交过整卷模拟</p>

    <div v-else class="layout">
      <aside class="card card-pad student-list">
        <button
          v-for="item in students"
          :key="item.user_id"
          class="student-item"
          :class="{ active: item.user_id === activeId }"
          type="button"
          @click="selectStudent(item)"
        >
          <span class="student-name">{{ item.name }}</span>
          <span class="muted small">{{ item.username }}</span>
          <span class="student-meta">
            {{ item.record_count }} 套
            <span v-if="item.pending_count" class="chip chip-warn">{{ item.pending_count }} 待批</span>
          </span>
        </button>
      </aside>

      <section class="card records-card">
        <div class="records-head">
          <h2 class="section-title">{{ active?.name ?? '学生' }}的整卷成绩</h2>
          <span class="muted small">最近交卷 {{ formatTime(active?.last_submitted_at ?? null) }}</span>
        </div>

        <p v-if="loadingRecords" class="loading">正在加载成绩…</p>
        <p v-else-if="!records.length" class="empty">该学生暂无整卷成绩</p>
        <table v-else class="records-table">
          <thead>
            <tr>
              <th>交卷时间</th>
              <th>试卷</th>
              <th>得分</th>
              <th>用时</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="record in records" :key="record.id">
              <td class="muted">{{ formatTime(record.created_at) }}</td>
              <td>{{ record.year }} · {{ record.paper }}</td>
              <td>
                <strong class="score">{{ record.score ?? 0 }}</strong>
                <span class="muted"> / {{ record.total_score ?? 0 }}</span>
              </td>
              <td>{{ record.duration ? `${Math.round(record.duration / 60)} 分钟` : '—' }}</td>
              <td>
                <RouterLink class="detail-link" :to="`/exams/${record.id}`">查看详情</RouterLink>
              </td>
            </tr>
          </tbody>
        </table>
      </section>
    </div>
  </div>
</template>

<style scoped>
.layout {
  display: grid;
  grid-template-columns: 240px minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}

.student-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 10px;
}

.student-item {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 2px 8px;
  padding: 10px 12px;
  border: 1px solid transparent;
  border-radius: 8px;
  background: none;
  text-align: left;
  cursor: pointer;
}

.student-item:hover {
  background: #f5f8fb;
}

.student-item.active {
  border-color: var(--c-primary);
  background: #f2f7fc;
}

.student-name {
  font-size: 14px;
}

.student-meta {
  grid-column: 1 / -1;
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--c-muted);
}

.records-card {
  overflow-x: auto;
}

.records-head {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: baseline;
  justify-content: space-between;
  padding: 14px 16px 0;
}

.section-title {
  margin: 0;
  font-size: 15px;
}

.records-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 14px;
}

.records-table th,
.records-table td {
  padding: 12px 16px;
  text-align: left;
  border-bottom: 1px solid var(--c-line);
  white-space: nowrap;
}

.records-table th {
  color: var(--c-muted);
  font-weight: 500;
  font-size: 13px;
}

.records-table tr:last-child td {
  border-bottom: none;
}

.score {
  color: var(--c-primary);
  font-size: 17px;
}

.detail-link {
  color: var(--c-primary);
}

.chip-warn {
  background: #fdf3e6;
  color: #a8651a;
}

@media (max-width: 760px) {
  .layout {
    grid-template-columns: 1fr;
  }
}
</style>
