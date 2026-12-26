<script setup lang="ts">
/**
 * 三维几何画板：把 question.geometry3d 的结构化数据渲染成可旋转、可缩放的三维图形。
 *
 * - three 体积较大，这里用动态 import 懒加载，构建时会被拆成独立 chunk；
 * - 鼠标拖动旋转、滚轮缩放，禁用平移（避免误拖丢视角）；
 * - 卸载时释放几何体、材质、贴图与渲染器，避免 WebGL 资源泄漏。
 */
import { onMounted, onUnmounted, ref, watch } from 'vue'
import type * as ThreeTypes from 'three'
import type { Geometry3DElement, Geometry3DSpec, Vec3 } from './geometry3d-spec'

const props = defineProps<{ spec: Geometry3DSpec }>()

/** 与平面几何画板保持一致的配色 */
const PRIMARY = '#1f4e79'
const ACCENT = '#b23c26'
const INK = '#1f3d5c'
const DEFAULT_HEIGHT = 400

/** OrbitControls 只用到这几个属性，用最小接口描述，避免依赖 examples 的类型声明 */
interface OrbitLike {
  enablePan: boolean
  enableZoom: boolean
  enableDamping: boolean
  dampingFactor: number
  minDistance: number
  maxDistance: number
  target: ThreeTypes.Vector3
  update: () => void
  dispose: () => void
}

interface OrbitCtor {
  new (camera: ThreeTypes.Camera, element: HTMLElement): OrbitLike
}

type ThreeLib = typeof import('three')

const hostEl = ref<HTMLDivElement | null>(null)
const error = ref('')
const ready = ref(false)

let lib: ThreeLib | null = null
let OrbitControls: OrbitCtor | null = null
let scene: ThreeTypes.Scene | null = null
let camera: ThreeTypes.PerspectiveCamera | null = null
let renderer: ThreeTypes.WebGLRenderer | null = null
let controls: OrbitLike | null = null
let frameId = 0
let buildToken = 0
let destroyed = false
let resizeObserver: ResizeObserver | null = null

function boardHeight(): number {
  return props.spec.height ?? DEFAULT_HEIGHT
}

function disposeMaterial(material: ThreeTypes.Material): void {
  const map = (material as ThreeTypes.MeshBasicMaterial).map
  map?.dispose()
  material.dispose()
}

function disposeScene(): void {
  if (frameId) window.cancelAnimationFrame(frameId)
  frameId = 0
  controls?.dispose()
  controls = null
  if (scene) {
    scene.traverse((object) => {
      const geometry = (object as Partial<ThreeTypes.Mesh>).geometry
      geometry?.dispose()
      const material = (object as Partial<ThreeTypes.Mesh>).material
      if (Array.isArray(material)) material.forEach(disposeMaterial)
      else if (material) disposeMaterial(material)
    })
    scene.clear()
    scene = null
  }
  if (renderer) {
    renderer.dispose()
    renderer.domElement.remove()
    renderer = null
  }
  camera = null
  ready.value = false
}

/** 收集元素涉及的坐标点，用于计算包围盒与相机距离 */
function elementPoints(element: Geometry3DElement): Vec3[] {
  switch (element.type) {
    case 'point':
    case 'label':
      return [element.pos]
    case 'segment':
      return [element.from, element.to]
    case 'polygon':
      return element.points
    case 'sphere': {
      const [x, y, z] = element.center
      const r = element.radius
      return [element.center, [x + r, y, z], [x, y + r, z], [x, y, z + r]]
    }
    case 'cylinder':
    case 'cone': {
      const [x, y, z] = element.center
      const r = element.radius
      return [
        element.center,
        [x, y + element.height, z],
        [x + r, y, z],
        [x, y, z + r],
      ]
    }
    case 'angle':
      return element.points
    default:
      return []
  }
}

/** 把坐标范围换算成「半边长」，作为相机距离与线宽的基准 */
function measure(elements: Geometry3DElement[]): { center: Vec3; half: number } {
  const points = elements.flatMap(elementPoints)
  if (!points.length) {
    const box = props.spec.boundingbox
    return { center: [0, 0, 0], half: box ? Math.max(box.x, box.y, box.z) / 2 : 1.5 }
  }
  const min: Vec3 = [Infinity, Infinity, Infinity]
  const max: Vec3 = [-Infinity, -Infinity, -Infinity]
  for (const point of points) {
    for (let axis = 0; axis < 3; axis += 1) {
      min[axis] = Math.min(min[axis], point[axis])
      max[axis] = Math.max(max[axis], point[axis])
    }
  }
  const center: Vec3 = [
    (min[0] + max[0]) / 2,
    (min[1] + max[1]) / 2,
    (min[2] + max[2]) / 2,
  ]
  let half = Math.max(max[0] - min[0], max[1] - min[1], max[2] - min[2]) / 2
  const box = props.spec.boundingbox
  if (box) half = Math.max(half, Math.max(box.x, box.y, box.z) / 2)
  return { center, half: Math.max(half, 0.5) }
}

/** 用 canvas 贴图做文字标签（Sprite 始终朝向相机，比 DOM 叠加层更省事） */
function makeTextSprite(text: string, pos: Vec3, color: string, sizeUnits: number): ThreeTypes.Sprite {
  if (!lib) throw new Error('三维引擎尚未加载')
  const three = lib
  const ratio = 2
  const fontSize = 44
  const font = `bold ${fontSize}px "Times New Roman", "SimSun", serif`
  const meter = document.createElement('canvas').getContext('2d')
  if (!meter) throw new Error('当前浏览器不支持文字画布')
  meter.font = font
  const width = Math.max(56, Math.ceil(meter.measureText(text).width) + 20)
  const height = fontSize + 18
  const canvas = document.createElement('canvas')
  canvas.width = width * ratio
  canvas.height = height * ratio
  const context = canvas.getContext('2d')
  if (!context) throw new Error('当前浏览器不支持文字画布')
  context.scale(ratio, ratio)
  context.font = font
  context.textAlign = 'center'
  context.textBaseline = 'middle'
  context.fillStyle = color
  context.fillText(text, width / 2, height / 2)
  const texture = new three.CanvasTexture(canvas)
  texture.colorSpace = three.SRGBColorSpace
  const sprite = new three.Sprite(
    new three.SpriteMaterial({ map: texture, transparent: true, depthTest: false }),
  )
  sprite.scale.set(sizeUnits * (width / height), sizeUnits, 1)
  sprite.position.set(pos[0], pos[1], pos[2])
  return sprite
}

function renderScene(three: ThreeLib): void {
  if (!hostEl.value || !OrbitControls) return
  const { center, half } = measure(props.spec.elements)
  const markerSize = Math.max(half * 0.024, 0.03)
  const labelSize = Math.max(half * 0.2, 0.24)

  scene = new three.Scene()
  scene.background = new three.Color('#ffffff')

  const width = Math.max(hostEl.value.clientWidth, 240)
  const height = boardHeight()
  camera = new three.PerspectiveCamera(45, width / height, 0.1, half * 200)
  renderer = new three.WebGLRenderer({ antialias: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.setSize(width, height, false)
  hostEl.value.appendChild(renderer.domElement)

  // 相机在三个方向各退一些，让立体图形有透视感
  const distance = half * 3.2
  camera.position.set(center[0] + distance * 0.75, center[1] + distance * 0.6, center[2] + distance)
  camera.lookAt(center[0], center[1], center[2])

  scene.add(new three.AmbientLight(0xffffff, 0.9))
  const light = new three.DirectionalLight(0xffffff, 0.7)
  light.position.set(center[0] + half * 3, center[1] + half * 5, center[2] + half * 2)
  scene.add(light)

  if (props.spec.axis) {
    // 坐标轴画在原点，便于对照题目坐标系
    scene.add(new three.AxesHelper(half * 1.4))
  }

  for (const element of props.spec.elements) {
    switch (element.type) {
      case 'point': {
        const dot = new three.Mesh(
          new three.SphereGeometry(markerSize, 16, 12),
          new three.MeshBasicMaterial({ color: element.color ?? PRIMARY }),
        )
        dot.position.set(element.pos[0], element.pos[1], element.pos[2])
        dot.renderOrder = 1
        scene.add(dot)
        if (element.label) {
          const [x, y, z] = element.pos
          // 标签往右上方挪一点，避免压住顶点小圆点
          scene.add(
            makeTextSprite(
              element.label,
              [x + labelSize * 0.55, y + labelSize * 0.5, z],
              INK,
              labelSize,
            ),
          )
        }
        break
      }
      case 'segment': {
        const points = [
          new three.Vector3(element.from[0], element.from[1], element.from[2]),
          new three.Vector3(element.to[0], element.to[1], element.to[2]),
        ]
        const color = element.color ?? PRIMARY
        if (element.dashed) {
          const line = new three.Line(
            new three.BufferGeometry().setFromPoints(points),
            new three.LineDashedMaterial({
              color,
              dashSize: half * 0.08,
              gapSize: half * 0.06,
            }),
          )
          line.computeLineDistances()
          scene.add(line)
        } else {
          scene.add(
            new three.Line(
              new three.BufferGeometry().setFromPoints(points),
              new three.LineBasicMaterial({ color }),
            ),
          )
        }
        break
      }
      case 'polygon': {
        if (element.points.length < 3) break
        const color = element.color ?? PRIMARY
        const vertices = element.points.map((p) => new three.Vector3(p[0], p[1], p[2]))
        // 平面凸多边形按第一个顶点扇形三角化即可
        const positions: number[] = []
        for (let index = 1; index < vertices.length - 1; index += 1) {
          for (const vertex of [vertices[0], vertices[index], vertices[index + 1]]) {
            positions.push(vertex.x, vertex.y, vertex.z)
          }
        }
        const geometry = new three.BufferGeometry()
        geometry.setAttribute('position', new three.Float32BufferAttribute(positions, 3))
        geometry.computeVertexNormals()
        scene.add(
          new three.Mesh(
            geometry,
            new three.MeshLambertMaterial({
              color,
              transparent: true,
              opacity: element.opacity ?? 0.12,
              side: three.DoubleSide,
              wireframe: element.wireframe ?? false,
              depthWrite: false,
            }),
          ),
        )
        scene.add(
          new three.Line(
            new three.BufferGeometry().setFromPoints([...vertices, vertices[0]]),
            new three.LineBasicMaterial({ color }),
          ),
        )
        break
      }
      case 'sphere': {
        const sphere = new three.Mesh(
          new three.SphereGeometry(element.radius, 36, 24),
          new three.MeshLambertMaterial({
            color: PRIMARY,
            transparent: true,
            opacity: element.opacity ?? 0.16,
            wireframe: element.wireframe ?? false,
          }),
        )
        sphere.position.set(element.center[0], element.center[1], element.center[2])
        scene.add(sphere)
        break
      }
      case 'cylinder': {
        const cylinder = new three.Mesh(
          new three.CylinderGeometry(element.radius, element.radius, element.height, 40),
          new three.MeshLambertMaterial({
            color: element.color ?? PRIMARY,
            transparent: true,
            opacity: element.opacity ?? 0.18,
          }),
        )
        cylinder.position.set(
          element.center[0],
          element.center[1] + element.height / 2,
          element.center[2],
        )
        scene.add(cylinder)
        break
      }
      case 'cone': {
        const cone = new three.Mesh(
          new three.ConeGeometry(element.radius, element.height, 40),
          new three.MeshLambertMaterial({
            color: element.color ?? PRIMARY,
            transparent: true,
            opacity: 0.18,
          }),
        )
        cone.position.set(element.center[0], element.center[1] + element.height / 2, element.center[2])
        scene.add(cone)
        break
      }
      case 'label': {
        scene.add(makeTextSprite(element.text, element.pos, INK, labelSize))
        break
      }
      case 'angle': {
        const [first, vertex, last] = element.points
        const v = new three.Vector3(vertex[0], vertex[1], vertex[2])
        const v1 = new three.Vector3(first[0], first[1], first[2]).sub(v)
        const v2 = new three.Vector3(last[0], last[1], last[2]).sub(v)
        if (v1.length() === 0 || v2.length() === 0) break
        const radius = Math.min(v1.length(), v2.length()) * 0.28
        const d1 = v1.clone().normalize()
        const d2 = v2.clone().normalize()
        // 两方向按比例混合再归一化，得到圆弧上的点
        const arc: ThreeTypes.Vector3[] = []
        const steps = 20
        for (let index = 0; index <= steps; index += 1) {
          const t = index / steps
          const direction = d1
            .clone()
            .multiplyScalar(1 - t)
            .add(d2.clone().multiplyScalar(t))
          if (direction.length() === 0) continue
          arc.push(v.clone().add(direction.normalize().multiplyScalar(radius)))
        }
        if (arc.length > 1) {
          scene.add(
            new three.Line(
              new three.BufferGeometry().setFromPoints(arc),
              new three.LineBasicMaterial({ color: ACCENT }),
            ),
          )
        }
        const middle = d1.clone().add(d2)
        const aim = middle.length() === 0 ? d1 : middle.normalize()
        const anchor = v.clone().add(aim.multiplyScalar(radius * 1.8))
        const degrees = (v1.angleTo(v2) * 180) / Math.PI
        scene.add(
          makeTextSprite(
            `${degrees.toFixed(1)}°`,
            [anchor.x, anchor.y, anchor.z],
            ACCENT,
            labelSize * 0.9,
          ),
        )
        break
      }
    }
  }

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enablePan = false
  controls.enableZoom = true
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.minDistance = half * 0.6
  controls.maxDistance = half * 12
  controls.target.set(center[0], center[1], center[2])
  controls.update()

  const loop = () => {
    frameId = window.requestAnimationFrame(loop)
    controls?.update()
    if (renderer && scene && camera) renderer.render(scene, camera)
  }
  loop()
  ready.value = true
}

function handleResize(): void {
  const host = hostEl.value
  if (!host || !renderer || !camera) return
  const width = host.clientWidth
  if (width < 40) return
  renderer.setSize(width, boardHeight(), false)
  camera.aspect = width / boardHeight()
  camera.updateProjectionMatrix()
}

async function build(): Promise<void> {
  error.value = ''
  const token = (buildToken += 1)
  disposeScene()
  try {
    if (!lib) lib = await import('three')
    if (!OrbitControls) {
      const module = await import('three/examples/jsm/controls/OrbitControls.js')
      OrbitControls = module.OrbitControls as unknown as OrbitCtor
    }
    // 加载期间组件已卸载或有新的构建请求：放弃本次渲染
    if (destroyed || token !== buildToken) return
    renderScene(lib)
  } catch (err) {
    if (token !== buildToken) return
    disposeScene()
    error.value = `三维图形配置无法渲染：${(err as Error).message}`
  }
}

onMounted(() => {
  window.addEventListener('resize', handleResize)
  if (hostEl.value && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(handleResize)
    resizeObserver.observe(hostEl.value)
  }
  void build()
})

watch(
  () => props.spec,
  () => {
    void build()
  },
  { deep: true },
)

onUnmounted(() => {
  destroyed = true
  window.removeEventListener('resize', handleResize)
  resizeObserver?.disconnect()
  resizeObserver = null
  disposeScene()
})
</script>

<template>
  <div class="geometry3d-wrap">
    <div
      ref="hostEl"
      class="geometry3d-board"
      :style="{ height: `${boardHeight()}px` }"
      data-geometry3d-board
    >
      <p v-if="!ready && !error" class="geometry3d-hint">正在加载三维视图…</p>
    </div>
    <p v-if="error" class="geometry3d-error">{{ error }}</p>
  </div>
</template>

<style scoped>
.geometry3d-wrap {
  margin: 12px 0;
}

.geometry3d-board {
  position: relative;
  width: 100%;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fff;
  overflow: hidden;
  touch-action: none;
}

.geometry3d-board :deep(canvas) {
  display: block;
  width: 100% !important;
  height: 100% !important;
}

.geometry3d-hint {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--c-muted);
  font-size: 13px;
}

.geometry3d-error {
  color: #b23c26;
  font-size: 13px;
  margin-top: 8px;
}
</style>
