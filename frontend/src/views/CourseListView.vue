<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { api } from '../api'
import type { LessonGroup, LessonSummary } from '../api/types'
import { useAuthStore } from '../stores/auth'

const router = useRouter()
const auth = useAuthStore()

const groups = ref<LessonGroup[]>([])
const loading = ref(true)
const error = ref('')
const moduleId = ref<number | null>(null)
const keyword = ref('')
const generating = ref<number | null>(null)
const message = ref('')

const moduleOptions = computed(() =>
  groups.value.map((group) => ({ id: group.module_id, name: group.module_name })),
)

// 模块筛选 + 关键字搜索（考点名 / 章节名）
const filteredGroups = computed(() => {
  const key = keyword.value.trim().toLowerCase()
  return groups.value
    .filter((group) => moduleId.value === null || group.module_id === moduleId.value)
    .map((group) => ({
      ...group,
      items: group.items.filter(
        (item) =>
          !key ||
          item.kp_name.toLowerCase().includes(key) ||
          (item.chapter_name ?? '').toLowerCase().includes(key),
      ),
    }))
    .filter((group) => group.items.length)
})

const total = computed(() => groups.value.reduce((sum, group) => sum + group.items.length, 0))
const builtTotal = computed(() =>
  groups.value.reduce((sum, group) => sum + group.items.filter((item) => item.has_lesson).length, 0),
)

function updatedText(item: LessonSummary): string {
  if (!item.updated_at) return '—'
  return item.updated_at.slice(0, 16).replace('T', ' ')
}

function openLesson(item: LessonSummary) {
  router.push(`/lessons/${item.kp_id}`)
}

async function generate(item: LessonSummary) {
  if (!auth.isLoggedIn) {
    router.push({ name: 'login', query: { redirect: `/lessons/${item.kp_id}` } })
    return
  }
  generating.value = item.kp_id
  error.value = ''
  message.value = ''
  try {
    await api.generateLesson(item.kp_id)
    message.value = `已为「${item.kp_name}」生成课程初稿`
    groups.value = await api.getLessons()
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    generating.value = null
  }
}

onMounted(async () => {
  try {
    groups.value = await api.getLessons()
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
        <h1 class="page-title">专题课程</h1>
        <p class="page-subtitle">
          以第三级考点为单位的课程化讲义：学习目标、分节讲解、例题与变式、易错小结
        </p>
      </div>
      <span class="muted small">共 {{ total }} 个考点 · 已建课程 {{ builtTotal }} 个</span>
    </div>

    <div class="toolbar card card-pad">
      <label class="field toolbar-field">
        <span class="field-label">模块</span>
        <select v-model="moduleId" class="select">
          <option :value="null">全部模块</option>
          <option v-for="option in moduleOptions" :key="option.id" :value="option.id">
            {{ option.name }}
          </option>
        </select>
      </label>
      <label class="field toolbar-field grow">
        <span class="field-label">关键字</span>
        <input v-model="keyword" class="input" type="search" placeholder="考点名或章节名" />
      </label>
    </div>

    <p v-if="message" class="notice chip-green">{{ message }}</p>
    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载专题课程…</p>

    <div v-else class="lesson-groups">
      <section v-for="group in filteredGroups" :key="group.module_id" class="lesson-group">
        <div class="section-head">
          <h2 class="section-title">{{ group.module_name }}</h2>
          <span class="muted small">{{ group.items.length }} 个考点</span>
        </div>

        <div class="lesson-grid">
          <article
            v-for="item in group.items"
            :key="item.kp_id"
            class="lesson-card card"
            @click="openLesson(item)"
          >
            <div class="row wrap gap-6">
              <span v-if="item.exam_frequency" class="chip chip-accent">{{ item.exam_frequency }}频</span>
              <span class="chip">{{ item.question_count }} 题</span>
              <span class="chip" :class="item.has_lesson ? 'chip-green' : ''">
                {{ item.has_lesson ? '已建课程' : '待建课程' }}
              </span>
            </div>
            <h3 class="lesson-name">{{ item.kp_name }}</h3>
            <p class="lesson-chapter">{{ item.chapter_name }}</p>
            <p class="lesson-time small muted">更新：{{ updatedText(item) }}</p>
            <div class="lesson-foot">
              <span class="lesson-enter">进入课程 →</span>
              <button
                v-if="!item.has_lesson"
                class="btn btn-sm"
                type="button"
                :disabled="generating === item.kp_id"
                @click.stop="generate(item)"
              >
                {{ generating === item.kp_id ? '生成中…' : '生成初稿' }}
              </button>
            </div>
          </article>
        </div>
      </section>

      <p v-if="!filteredGroups.length" class="empty">没有匹配的考点</p>
    </div>
  </div>
</template>

<style scoped>
.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-end;
  gap: 12px;
  margin-bottom: 18px;
  padding: 14px 18px;
}

.toolbar-field {
  min-width: 180px;
}

.toolbar-field.grow {
  flex: 1;
}

.notice {
  display: inline-block;
  margin-bottom: 14px;
  padding: 4px 12px;
}

.lesson-group {
  margin-bottom: 26px;
}

.lesson-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(248px, 1fr));
  gap: 12px;
}

.lesson-card {
  position: relative;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  cursor: pointer;
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.lesson-card:hover {
  border-color: #c8d6e5;
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.lesson-name {
  font-size: 17px;
}

.lesson-chapter {
  font-size: 12px;
  color: var(--c-muted);
}

.lesson-foot {
  margin-top: auto;
  padding-top: 8px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.lesson-enter {
  font-size: 13px;
  color: var(--c-primary);
  opacity: 0;
  transition: opacity 0.18s ease;
}

.lesson-card:hover .lesson-enter {
  opacity: 1;
}
</style>
