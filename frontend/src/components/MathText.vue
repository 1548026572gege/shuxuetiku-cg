<script setup lang="ts">
import katex from 'katex'
import { computed } from 'vue'

const props = withDefaults(defineProps<{ text?: string | null }>(), { text: '' })

interface Segment {
  math: boolean
  value: string
  display: boolean
}

const segments = computed<Segment[]>(() => {
  const source = props.text ?? ''
  const result: Segment[] = []
  const regex = /\$\$([\s\S]+?)\$\$|\$([^$]+?)\$/g
  let lastIndex = 0
  let match: RegExpExecArray | null

  while ((match = regex.exec(source)) !== null) {
    if (match.index > lastIndex) {
      result.push({ math: false, value: source.slice(lastIndex, match.index), display: false })
    }
    if (match[1] !== undefined) {
      result.push({ math: true, value: match[1], display: true })
    } else {
      result.push({ math: true, value: match[2], display: false })
    }
    lastIndex = regex.lastIndex
  }
  if (lastIndex < source.length) {
    result.push({ math: false, value: source.slice(lastIndex), display: false })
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
