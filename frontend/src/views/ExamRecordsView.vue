<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { ExamRecord } from '../api/types'

const records = ref<ExamRecord[]>([])
const loading = ref(true)
const error = ref('')

function formatDuration(seconds: number | null): string {
  if (!seconds) return '—'
  return `${Math.round(seconds / 60)} 分钟`
}

onMounted(async () => {
  try {
    records.value = await api.listExamRecords()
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
        <h1 class="page-title">模拟成绩</h1>
        <p class="page-subtitle">整卷限时模拟的客观题得分与用时（解答题不自动计分）</p>
      </div>
      <RouterLink class="btn btn-primary" to="/papers">去选一套卷</RouterLink>
    </div>

    <p v-if="loading" class="loading">正在加载成绩…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="!records.length" class="empty">还没有模拟成绩，先到真题卷库选择一套试卷开始限时模拟</p>

    <div v-else class="card records-card">
      <table class="records-table">
        <thead>
          <tr>
            <th>时间</th>
            <th>试卷</th>
            <th>客观题得分</th>
            <th>用时</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="record in records" :key="record.id">
            <td class="muted">{{ record.created_at.slice(0, 16).replace('T', ' ') }}</td>
            <td>{{ record.year }} · {{ record.paper }}</td>
            <td>
              <strong class="score">{{ record.score }}</strong>
              <span class="muted"> / {{ record.total_score }}</span>
            </td>
            <td>{{ formatDuration(record.duration) }}</td>
            <td>
              <RouterLink
                class="detail-link"
                :to="`/papers/real?year=${record.year}&paper=${encodeURIComponent(record.paper ?? '')}&version=analysis`"
              >
                看解析
              </RouterLink>
            </td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<style scoped>
.records-card {
  overflow-x: auto;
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
</style>
