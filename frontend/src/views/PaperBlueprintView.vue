<script setup lang="ts">
import { onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import type { PaperBlueprint } from '../api/types'

const route = useRoute()
const paperId = Number(route.params.id)
const blueprint = ref<PaperBlueprint | null>(null)
const loading = ref(true)
const error = ref('')

const DIFFICULTY_LABELS: Record<number, string> = { 1: '易', 2: '较易', 3: '中', 4: '较难', 5: '难' }

function print() {
  window.print()
}

onMounted(async () => {
  document.body.classList.add('print-mode')
  try {
    blueprint.value = await api.getPaperBlueprint(paperId)
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
})

onUnmounted(() => document.body.classList.remove('print-mode'))
</script>

<template>
  <div class="container page">
    <div class="toolbar">
      <RouterLink class="btn btn-sm" :to="`/papers/custom/${paperId}`">← 返回试卷</RouterLink>
      <button class="btn btn-sm btn-primary" type="button" @click="print">打印 / 导出 PDF</button>
    </div>

    <p v-if="loading" class="loading">正在生成细目表…</p>
    <p v-else-if="error" class="empty">{{ error }}</p>

    <template v-else-if="blueprint">
      <section class="card card-pad">
        <h1 class="bp-title">{{ blueprint.title }} · 双向细目表</h1>
        <p class="muted small">共 {{ blueprint.question_count }} 题 · 满分 {{ blueprint.total_score }} 分</p>

        <div class="table-wrap">
          <table class="bp-table">
            <thead>
              <tr>
                <th>模块 \ 题型</th>
                <th v-for="column in blueprint.columns" :key="column.question_type">{{ column.label }}</th>
                <th>合计</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="row in blueprint.rows" :key="row.module_name">
                <td class="module-cell">{{ row.module_name }}</td>
                <td v-for="cell in row.cells" :key="cell.question_type">
                  <template v-if="cell.count">{{ cell.count }} 题 / {{ cell.score }} 分</template>
                  <span v-else class="muted">—</span>
                </td>
                <td><strong>{{ row.total_count }} 题 / {{ row.total_score }} 分</strong></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-for="warning in blueprint.warnings" :key="warning" class="warning small">{{ warning }}</p>
      </section>

      <section v-if="blueprint.checks.length" class="card card-pad">
        <h2 class="section-title">组卷规则覆盖检查</h2>
        <ul class="checks">
          <li v-for="check in blueprint.checks" :key="check.name" :class="{ failed: !check.passed }">
            <span class="check-icon">{{ check.passed ? '✓' : '✗' }}</span>
            <span class="check-name">{{ check.name }}</span>
            <span class="muted small">要求 {{ check.expected }}，实际 {{ check.actual }}</span>
          </li>
        </ul>
      </section>

      <section class="card card-pad">
        <h2 class="section-title">逐题明细</h2>
        <div class="table-wrap">
          <table class="bp-table">
            <thead>
              <tr>
                <th>题号</th><th>来源</th><th>题型</th><th>分值</th><th>难度</th><th>模块</th><th>考点</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in blueprint.items" :key="item.question_id">
                <td>{{ item.order_no }}</td>
                <td>
                  <RouterLink class="code-link" :to="`/questions/${item.question_id}`">{{ item.code }}</RouterLink>
                </td>
                <td>{{ item.type_label }}</td>
                <td>{{ item.score ?? '—' }}</td>
                <td>{{ DIFFICULTY_LABELS[item.difficulty] ?? item.difficulty }}</td>
                <td>{{ item.module_name }}</td>
                <td class="muted">{{ item.kp_names.join('、') || '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  justify-content: space-between;
  margin-bottom: 14px;
}

.bp-title {
  font-size: 22px;
  margin-bottom: 6px;
}

.table-wrap {
  overflow-x: auto;
  margin-top: 14px;
}

.bp-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.bp-table th,
.bp-table td {
  padding: 9px 12px;
  border: 1px solid var(--c-line);
  text-align: left;
}

.bp-table th {
  background: var(--c-primary-soft);
  color: var(--c-ink-soft);
  font-weight: 600;
}

.module-cell {
  font-weight: 600;
  color: var(--c-primary);
}

.warning {
  color: #b26a21;
  margin-top: 10px;
}

.section-title {
  font-size: 17px;
  margin-bottom: 6px;
}

.checks {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.checks li {
  display: flex;
  align-items: center;
  gap: 10px;
  font-size: 14px;
}

.check-icon {
  color: #237a3c;
  font-weight: 700;
}

.checks li.failed .check-icon {
  color: #b23c26;
}

.checks li.failed .check-name {
  color: #b23c26;
}

.code-link {
  color: var(--c-primary);
  font-family: var(--font-mono);
  font-size: 12px;
}

section.card {
  margin-bottom: 14px;
}

@media print {
  .toolbar {
    display: none;
  }

  .card {
    border: none;
    box-shadow: none;
    padding: 0 0 16px;
  }
}
</style>
