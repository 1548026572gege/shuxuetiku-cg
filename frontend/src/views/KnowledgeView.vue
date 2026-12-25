<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { KPNode } from '../api/types'
import KnowledgeTree from '../components/KnowledgeTree.vue'

const tree = ref<KPNode[]>([])
const selected = ref<KPNode | null>(null)
const loading = ref(true)
const error = ref('')

const LEVEL_LABELS: Record<number, string> = { 1: '模块', 2: '章节', 3: '考点', 4: '题型' }

const path = computed<KPNode[]>(() => {
  if (!selected.value) return []
  const targetId = selected.value.id
  const result: KPNode[] = []

  const walk = (nodes: KPNode[], stack: KPNode[]): boolean => {
    for (const node of nodes) {
      const next = [...stack, node]
      if (node.id === targetId) {
        result.push(...next)
        return true
      }
      if (node.children.length && walk(node.children, next)) return true
    }
    return false
  }

  walk(tree.value, [])
  return result
})

const trend = computed(() => {
  for (let index = path.value.length - 1; index >= 0; index -= 1) {
    const node = path.value[index]
    if (node.exam_trend) return node.exam_trend
  }
  return ''
})

const summary = computed(() => {
  const count = (level: number) => {
    let total = 0
    const walk = (nodes: KPNode[]) => {
      for (const node of nodes) {
        if (node.level === level) total += 1
        walk(node.children)
      }
    }
    walk(tree.value)
    return total
  }
  return { modules: count(1), chapters: count(2), points: count(3), topics: count(4) }
})

function selectNode(node: KPNode) {
  selected.value = node
}

onMounted(async () => {
  try {
    tree.value = await api.getKnowledgeTree()
    selected.value = tree.value[0] ?? null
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
        <h1 class="page-title">知识体系</h1>
        <p class="page-subtitle">模块 — 章节 — 考点 — 题型 四级结构，对接教材与高考考纲</p>
      </div>
      <div class="row wrap gap-8 small muted">
        <span>{{ summary.modules }} 个模块</span>
        <span>·</span>
        <span>{{ summary.chapters }} 个章节</span>
        <span>·</span>
        <span>{{ summary.points }} 个考点</span>
        <span>·</span>
        <span>{{ summary.topics }} 个题型</span>
      </div>
    </div>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载知识体系…</p>

    <div v-else class="knowledge-layout">
      <aside class="tree-panel card">
        <ul class="tree-root">
          <KnowledgeTree
            v-for="node in tree"
            :key="node.id"
            :node="node"
            :selected-id="selected?.id ?? null"
            @select="selectNode"
          />
        </ul>
      </aside>

      <section class="detail-panel" v-if="selected">
        <nav class="kp-path small">
          <template v-for="(node, index) in path" :key="node.id">
            <span v-if="index > 0" class="path-sep">/</span>
            <button class="path-link" type="button" @click="selectNode(node)">{{ node.name }}</button>
          </template>
        </nav>

        <div class="card card-pad">
          <div class="row wrap gap-8">
            <span class="chip chip-primary">{{ LEVEL_LABELS[selected.level] }}</span>
            <span v-if="selected.exam_frequency" class="chip chip-accent">{{ selected.exam_frequency }}</span>
            <span v-if="selected.question_count" class="chip">{{ selected.question_count }} 道相关题目</span>
          </div>

          <h2 class="kp-title">{{ selected.name }}</h2>

          <dl class="kp-attrs">
            <div v-if="selected.difficulty_range">
              <dt>难度区间</dt>
              <dd>{{ selected.difficulty_range }}</dd>
            </div>
            <div v-if="selected.score_range">
              <dt>常见分值</dt>
              <dd>{{ selected.score_range }}</dd>
            </div>
            <div v-if="selected.literacy">
              <dt>核心素养</dt>
              <dd>{{ selected.literacy }}</dd>
            </div>
            <div>
              <dt>子节点</dt>
              <dd>{{ selected.children.length }} 个</dd>
            </div>
          </dl>

          <div v-if="trend" class="trend-box">
            <h3 class="trend-title">命题趋势</h3>
            <p>{{ trend }}</p>
          </div>

          <div v-if="selected.children.length" class="children-block">
            <h3 class="trend-title">下级内容</h3>
            <div class="row wrap gap-8">
              <button
                v-for="child in selected.children"
                :key="child.id"
                class="chip child-chip"
                type="button"
                @click="selectNode(child)"
              >
                {{ child.name }}
                <span v-if="child.question_count" class="child-count">{{ child.question_count }}</span>
              </button>
            </div>
          </div>

          <div class="row wrap gap-8 kp-actions">
            <RouterLink class="btn btn-primary" :to="`/questions?kp_id=${selected.id}`">
              查看该{{ LEVEL_LABELS[selected.level] }}相关题目
            </RouterLink>
            <RouterLink class="btn" to="/topics">按题型专题学习</RouterLink>
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.knowledge-layout {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 18px;
  align-items: start;
}

.tree-panel {
  position: sticky;
  top: 88px;
  padding: 14px 12px;
  max-height: calc(100vh - 120px);
  overflow-y: auto;
}

.tree-root {
  margin: 0;
  padding: 0;
}

.kp-path {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 4px;
  color: var(--c-muted);
  margin-bottom: 12px;
}

.path-link {
  border: none;
  background: none;
  padding: 0;
  color: var(--c-muted);
  font-size: 12.5px;
}

.path-link:hover {
  color: var(--c-primary);
  text-decoration: underline;
}

.path-sep {
  color: var(--c-line-strong);
}

.kp-title {
  font-size: 24px;
  margin: 12px 0 18px;
}

.kp-attrs {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: 12px 20px;
  margin: 0 0 18px;
  padding: 16px 18px;
  background: #fafbfc;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
}

.kp-attrs dt {
  font-size: 12px;
  color: var(--c-muted);
  margin-bottom: 2px;
}

.kp-attrs dd {
  margin: 0;
  font-size: 14px;
  color: var(--c-ink-soft);
}

.trend-box {
  padding: 16px 18px;
  border-left: 3px solid var(--c-accent);
  background: var(--c-accent-soft);
  border-radius: 0 var(--radius-md) var(--radius-md) 0;
  margin-bottom: 18px;
}

.trend-title {
  font-size: 14px;
  color: var(--c-accent);
  margin-bottom: 6px;
}

.trend-box p {
  font-size: 14px;
  line-height: 1.9;
  color: var(--c-ink-soft);
}

.children-block {
  margin-bottom: 20px;
}

.child-chip {
  cursor: pointer;
  border: 1px solid var(--c-line);
  background: var(--c-surface);
  transition: all 0.16s ease;
}

.child-chip:hover {
  border-color: var(--c-primary);
  color: var(--c-primary);
  background: var(--c-primary-soft);
}

.child-count {
  color: var(--c-muted);
  font-size: 11px;
}

.kp-actions {
  padding-top: 16px;
  border-top: 1px dashed var(--c-line);
}

@media (max-width: 900px) {
  .knowledge-layout {
    grid-template-columns: 1fr;
  }

  .tree-panel {
    position: static;
    max-height: 380px;
  }
}
</style>
