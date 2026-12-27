<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { TopicSummary } from '../api/types'

const topics = ref<TopicSummary[]>([])
const loading = ref(true)
const error = ref('')

const groups = computed(() => {
  const map = new Map<string, TopicSummary[]>()
  for (const topic of topics.value) {
    const key = topic.module_name ?? '其他'
    const list = map.get(key) ?? []
    list.push(topic)
    map.set(key, list)
  }
  return Array.from(map.entries()).map(([moduleName, items]) => ({ moduleName, items }))
})

onMounted(async () => {
  try {
    topics.value = await api.getTopics()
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
        <h1 class="page-title">题型专题</h1>
        <p class="page-subtitle">
          按“知识模块 + 解题方法 + 题目形态”组织，每个题型对应一组母题、变式与真题 ·
          <RouterLink class="course-link" to="/lessons">按课程学习 → 专题课程</RouterLink>
        </p>
      </div>
      <span class="muted small">共 {{ topics.length }} 个题型模型</span>
    </div>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载题型专题…</p>

    <div v-else class="topic-groups">
      <section v-for="group in groups" :key="group.moduleName" class="topic-group">
        <div class="section-head">
          <h2 class="section-title">{{ group.moduleName }}</h2>
          <span class="muted small">{{ group.items.length }} 个题型</span>
        </div>

        <div class="topic-grid">
          <RouterLink
            v-for="topic in group.items"
            :key="topic.id"
            :to="`/questions?kp_id=${topic.id}`"
            class="topic-card card"
          >
            <div class="row wrap gap-6">
              <span v-if="topic.exam_frequency" class="chip chip-accent">{{ topic.exam_frequency }}</span>
              <span class="chip">{{ topic.question_count }} 题</span>
            </div>
            <h3 class="topic-name">{{ topic.name }}</h3>
            <p class="topic-parent">{{ topic.parent_name }}</p>
            <p v-if="topic.difficulty_range" class="topic-diff small muted">难度：{{ topic.difficulty_range }}</p>
            <span class="topic-arrow">进入专题 →</span>
          </RouterLink>
        </div>
      </section>

      <p v-if="!groups.length" class="empty">暂无题型数据</p>
    </div>
  </div>
</template>

<style scoped>
.topic-groups {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.course-link {
  color: var(--c-primary);
}

.course-link:hover {
  text-decoration: underline;
}

.topic-group {
  margin-bottom: 26px;
}

.topic-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 12px;
}

.topic-card {
  position: relative;
  padding: 18px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.topic-card:hover {
  border-color: #c8d6e5;
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.topic-name {
  font-size: 17px;
}

.topic-parent {
  font-size: 12px;
  color: var(--c-muted);
}

.topic-diff {
  line-height: 1.6;
}

.topic-arrow {
  margin-top: auto;
  padding-top: 8px;
  font-size: 13px;
  color: var(--c-primary);
  opacity: 0;
  transition: opacity 0.18s ease;
}

.topic-card:hover .topic-arrow {
  opacity: 1;
}
</style>
