<script setup lang="ts">
import { computed } from 'vue'
import MathText from './MathText.vue'
import type { QuestionBrief } from '../api/types'

const props = defineProps<{ question: QuestionBrief; keyword?: string }>()

// 搜索关键词高亮：仅对不含 LaTeX 的纯文本题干预处理，含公式时仍走 KaTeX 渲染
const highlightHtml = computed(() => {
  const keyword = props.keyword?.trim()
  const text = props.question.stem
  if (!keyword || text.includes('$') || text.includes('\\')) return ''
  if (!text.toLowerCase().includes(keyword.toLowerCase())) return ''
  const escaped = text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
  const pattern = new RegExp(keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi')
  return escaped.replace(pattern, (match) => `<mark>${match}</mark>`)
})

const originClass = computed(() => {
  switch (props.question.origin) {
    case '真题':
      return 'chip-primary'
    case '母题':
      return 'chip-accent'
    case '变式':
      return 'chip-green'
    default:
      return ''
  }
})
</script>

<template>
  <article class="q-card card">
    <div class="q-head">
      <span class="q-code">{{ question.code }}</span>
      <span class="chip" :class="originClass">{{ question.origin }}</span>
      <span class="chip">{{ question.type_label }}</span>
      <span class="chip">{{ question.difficulty_label }}</span>
      <span v-if="question.school_id" class="chip chip-accent" title="校本题库的私有题目">校本</span>
      <span class="spacer" />
      <span class="muted small q-source">{{ question.source_label }}</span>
      <slot name="actions" />
    </div>

    <div v-if="highlightHtml" class="q-stem" v-html="highlightHtml"></div>
    <div v-else class="q-stem">
      <MathText :text="question.stem" />
    </div>

    <div class="q-foot">
      <span v-if="question.primary_kp" class="chip chip-primary">{{ question.primary_kp.name }}</span>
      <span v-for="tag in question.tags" :key="tag.id" class="chip">{{ tag.name }}</span>
      <span class="spacer" />
      <RouterLink class="detail-link" :to="`/questions/${question.id}`">查看解析 →</RouterLink>
    </div>
  </article>
</template>

<style scoped>
.q-card {
  padding: 18px 20px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
}

.q-card:hover {
  border-color: #c8d6e5;
  box-shadow: var(--shadow-md);
  transform: translateY(-1px);
}

.q-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.q-code {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--c-muted);
  letter-spacing: 0.02em;
}

.q-source {
  margin-left: auto;
}

.q-stem {
  margin: 12px 0 14px;
  font-size: 15px;
  line-height: 1.85;
  color: var(--c-ink);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.q-stem :deep(mark) {
  background: #ffe9a8;
  border-radius: 2px;
  padding: 0 1px;
}

.q-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
}

.detail-link {
  font-size: 13px;
  color: var(--c-primary);
  white-space: nowrap;
}

.detail-link:hover {
  text-decoration: underline;
}
</style>
