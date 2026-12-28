<script setup lang="ts">
import katex from 'katex'
import { computed } from 'vue'

const props = withDefaults(defineProps<{ text?: string | null; keyword?: string }>(), {
  text: '',
  keyword: '',
})

interface Segment {
  math: boolean
  value: string
  display: boolean
  html: string | null
}

function escapeHtml(text: string): string {
  return text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
}

// 命中关键词的非公式片段转成带 <mark> 的 HTML；未命中返回 null，仍按纯文本渲染
function highlight(value: string): string | null {
  const keyword = props.keyword.trim()
  if (!keyword || !value.toLowerCase().includes(keyword.toLowerCase())) return null
  const pattern = new RegExp(keyword.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'), 'gi')
  return escapeHtml(value).replace(pattern, (match) => `<mark>${match}</mark>`)
}

const segments = computed<Segment[]>(() => {
  const source = props.text ?? ''
  const result: Segment[] = []
  const regex = /\$\$([\s\S]+?)\$\$|\$([^$]+?)\$/g
  let lastIndex = 0
  let match: RegExpExecArray | null

  while ((match = regex.exec(source)) !== null) {
    if (match.index > lastIndex) {
      const plain = source.slice(lastIndex, match.index)
      result.push({ math: false, value: plain, display: false, html: highlight(plain) })
    }
    if (match[1] !== undefined) {
      result.push({ math: true, value: match[1], display: true, html: null })
    } else {
      result.push({ math: true, value: match[2], display: false, html: null })
    }
    lastIndex = regex.lastIndex
  }
  if (lastIndex < source.length) {
    const plain = source.slice(lastIndex)
    result.push({ math: false, value: plain, display: false, html: highlight(plain) })
  }
  return result
})

function render(value: string, display: boolean): string {
  try {
    return katex.renderToString(value, {
      displayMode: display,
      throwOnError: false,
      strict: false,
      output: 'html',
    })
  } catch {
    return value
  }
}
</script>

<template>
  <span class="math-text">
    <template v-for="(segment, index) in segments" :key="index">
      <span v-if="segment.math" v-html="render(segment.value, segment.display)"></span>
      <span v-else-if="segment.html" v-html="segment.html"></span>
      <template v-else>{{ segment.value }}</template>
    </template>
  </span>
</template>

<style scoped>
.math-text {
  white-space: pre-wrap;
  word-break: break-word;
}
</style>
