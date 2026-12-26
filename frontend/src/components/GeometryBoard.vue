<script setup lang="ts">
import { onMounted, onUnmounted, ref, watch } from 'vue'
import JXG from 'jsxgraph'
import { compileExpression, type GeometrySpec } from './geometry-spec'

const props = defineProps<{ spec: GeometrySpec }>()

const boardEl = ref<HTMLDivElement | null>(null)
const error = ref('')
let board: JXG.Board | null = null

function onResize() {
  // 以外层容器宽度为准，避免 JSXGraph 写回内联尺寸造成的反馈循环
  const wrap = boardEl.value?.parentElement
  if (!board || !wrap) return
  const width = wrap.clientWidth
  if (width > 100) {
    board.resizeContainer(width, props.spec.height ?? 360)
    board.update()
  }
}

function build() {
  if (!boardEl.value) return
  error.value = ''
  if (board) {
    JXG.JSXGraph.freeBoard(board)
    board = null
  }
  try {
    board = JXG.JSXGraph.initBoard(boardEl.value, {
      boundingbox: props.spec.boundingbox ?? [-5, 5, 5, -5],
      axis: props.spec.axis ?? false,
      showCopyright: false,
      showNavigation: false,
      keepAspectRatio: true,
      pan: { enabled: false },
      zoom: { wheel: false },
    })
    const objects = new Map<string, any>()
    const sliders = new Map<string, any>()

    for (const element of props.spec.elements) {
      const color = 'color' in element ? element.color : undefined
      switch (element.type) {
        case 'point': {
          const point = board.create('point', element.coords, {
            name: element.label ?? element.id,
            withLabel: true,
            fixed: element.fixed ?? false,
            visible: !element.hidden,
            size: element.size ?? 3,
            fillColor: color ?? '#1f4e79',
            strokeColor: color ?? '#1f4e79',
          })
          objects.set(element.id, point)
          break
        }
        case 'segment':
        case 'line':
        case 'arrow': {
          const created = board.create(element.type, [objects.get(element.from), objects.get(element.to)], {
            strokeColor: color ?? '#1f4e79',
            dash: element.dash ? 2 : 0,
            name: element.label,
            withLabel: Boolean(element.label),
          })
          if (element.id) objects.set(element.id, created)
          break
        }
        case 'circle': {
          const args = element.through
            ? [objects.get(element.center), objects.get(element.through)]
            : [objects.get(element.center), element.radius ?? 1]
          const created = board.create('circle', args, { strokeColor: color ?? '#1f4e79' })
          if (element.id) objects.set(element.id, created)
          break
        }
        case 'polygon': {
          const created = board.create('polygon', element.vertices.map((id) => objects.get(id)), {
            fillColor: element.fill ?? '#1f4e79',
            fillOpacity: element.opacity ?? 0.08,
            borders: { strokeColor: color ?? '#1f4e79' },
            vertices: { visible: false },
          })
          if (element.id) objects.set(element.id, created)
          break
        }
        case 'midpoint': {
          const created = board.create('midpoint', [objects.get(element.from), objects.get(element.to)], {
            name: element.label ?? element.id,
            withLabel: true,
            visible: !element.hidden,
            size: 2,
            fillColor: '#b23c26',
            strokeColor: '#b23c26',
          })
          objects.set(element.id, created)
          break
        }
        case 'intersection': {
          const created = board.create(
            'intersection',
            [objects.get(element.of[0]), objects.get(element.of[1]), element.index ?? 0],
            { name: element.label ?? element.id, withLabel: true, size: 3, fillColor: '#b23c26', strokeColor: '#b23c26' },
          )
          objects.set(element.id, created)
          break
        }
        case 'slider': {
          const created = board.create(
            'slider',
            [element.position ?? [[-4.5, -4], [-1.5, -4]], [element.min, element.initial, element.max]],
            { name: element.label ?? element.id, snapWidth: 0.01, withLabel: true },
          )
          sliders.set(element.id, created)
          break
        }
        case 'function': {
          const params = element.params ?? []
          const evaluate = compileExpression(element.fn, params)
          const created = board.create(
            'functiongraph',
            [
              (x: number) => {
                const values = params.map((name) => sliders.get(name)?.Value() ?? 0)
                return evaluate(x, ...values)
              },
            ],
            { strokeColor: color ?? '#b23c26', strokeWidth: 2 },
          )
          if (element.id) objects.set(element.id, created)
          break
        }
        case 'text':
          board.create('text', [element.at[0], element.at[1], element.content], { fontSize: 14 })
          break
      }
    }
    board.update()
  } catch (err) {
    error.value = `图形配置无法渲染：${(err as Error).message}`
  }
}

onMounted(() => {
  build()
  window.addEventListener('resize', onResize)
})

watch(() => props.spec, build, { deep: true })

onUnmounted(() => {
  window.removeEventListener('resize', onResize)
  if (board) JXG.JSXGraph.freeBoard(board)
})
</script>

<template>
  <div class="geometry-wrap">
    <div ref="boardEl" class="geometry-board" :style="{ height: `${spec.height ?? 360}px` }" />
    <p v-if="error" class="geometry-error">{{ error }}</p>
  </div>
</template>

<style scoped>
.geometry-wrap {
  margin: 12px 0;
}

.geometry-board {
  width: 100%;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fff;
  overflow: hidden;
}

.geometry-error {
  color: #b23c26;
  font-size: 13px;
  margin-top: 8px;
}
</style>
