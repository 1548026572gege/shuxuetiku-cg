<script setup lang="ts">
import { ref } from 'vue'
import type { KPNode } from '../api/types'

const props = withDefaults(
  defineProps<{
    node: KPNode
    selectedId: number | null
    depth?: number
  }>(),
  { depth: 0 },
)

const emit = defineEmits<{ select: [node: KPNode] }>()

const open = ref(props.depth <= 1 || props.selectedId === props.node.id)
const levelClass = ['', 'lv-module', 'lv-chapter', 'lv-point', 'lv-topic'][props.node.level] ?? ''

function handleSelect() {
  emit('select', props.node)
  if (props.node.children.length) open.value = true
}
</script>

<template>
  <li class="tree-node">
    <div class="tree-row" :class="{ selected: selectedId === node.id }" :style="{ paddingLeft: `${depth * 14 + 8}px` }">
      <button
        v-if="node.children.length"
        class="caret"
        type="button"
        :class="{ open }"
        :aria-label="open ? '收起' : '展开'"
        @click.stop="open = !open"
      >
        ▸
      </button>
      <span v-else class="caret-placeholder"></span>

      <button class="tree-label" type="button" @click="handleSelect">
        <span class="tree-name" :class="levelClass">{{ node.name }}</span>
        <span v-if="node.question_count" class="tree-count">{{ node.question_count }}</span>
      </button>
    </div>

    <ul v-if="open && node.children.length" class="tree-children">
      <KnowledgeTree
        v-for="child in node.children"
        :key="child.id"
        :node="child"
        :selected-id="selectedId"
        :depth="depth + 1"
        @select="emit('select', $event)"
      />
    </ul>
  </li>
</template>

<style scoped>
.tree-node {
  list-style: none;
}

.tree-row {
  display: flex;
  align-items: center;
  gap: 4px;
  border-radius: var(--radius-sm);
  transition: background 0.15s ease;
}

.tree-row:hover {
  background: #f1f4f8;
}

.tree-row.selected {
  background: var(--c-primary-soft);
}

.caret {
  width: 18px;
  height: 22px;
  border: none;
  background: none;
  color: var(--c-muted);
  font-size: 11px;
  line-height: 1;
  transition: transform 0.16s ease;
  flex-shrink: 0;
}

.caret.open {
  transform: rotate(90deg);
}

.caret-placeholder {
  width: 18px;
  flex-shrink: 0;
}

.tree-label {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 8px;
  border: none;
  background: none;
  padding: 5px 4px;
  text-align: left;
  min-width: 0;
}

.tree-name {
  font-size: 13.5px;
  color: var(--c-ink-soft);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tree-row.selected .tree-name {
  color: var(--c-primary);
  font-weight: 600;
}

.lv-module {
  font-family: var(--font-serif);
  font-size: 14.5px;
  color: var(--c-ink);
}

.lv-chapter {
  color: var(--c-ink-soft);
}

.lv-point,
.lv-topic {
  font-size: 13px;
  color: var(--c-muted);
}

.tree-count {
  margin-left: auto;
  font-size: 11px;
  color: var(--c-muted);
  background: #eef1f5;
  border-radius: 999px;
  padding: 0 6px;
  flex-shrink: 0;
}

.tree-children {
  margin: 0;
  padding: 0;
}
</style>
