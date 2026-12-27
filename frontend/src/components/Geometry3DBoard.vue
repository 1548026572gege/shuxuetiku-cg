<script setup lang="ts">
/**
 * 三维几何画板：把 question.geometry3d 的结构化数据渲染成可旋转、可缩放、可拖动的三维图形。
 *
 * - three 体积较大，这里用动态 import 懒加载，构建时会被拆成独立 chunk；
 * - 点位注册表：先把所有 `point` 元素解析成 Map<id, Vector3>，其余元素的坐标可以写 `id` 引用；
 * - 拖拽联动：`draggable` 的点带一个大半径不可见拾取球，按住后在与相机平行的平面内移动，
 *   引用该点的棱、面、球、标签、向量与二面角数值同步刷新；
 * - 按需渲染：只在旋转、缩放、拖动、尺寸变化后重绘，静止时不跑渲染循环；
 * - 卸载时释放几何体、材质、贴图与渲染器，避免 WebGL 资源泄漏。
 */
import { onMounted, onUnmounted, ref, watch } from 'vue'
import type * as ThreeTypes from 'three'
import type { Coord, Geometry3DElement, Geometry3DSpec, Vec3 } from './geometry3d-spec'

const props = defineProps<{ spec: Geometry3DSpec }>()

/** 与平面几何画板保持一致的配色 */
const PRIMARY = '#1f4e79'
const ACCENT = '#b23c26'
const INK = '#1f3d5c'
const DEFAULT_HEIGHT = 400

/** OrbitControls 只用到这几个成员，用最小接口描述，避免依赖 examples 的类型声明 */
interface OrbitLike {
  enabled: boolean
  enablePan: boolean
  enableZoom: boolean
  enableDamping: boolean
  minDistance: number
  maxDistance: number
  target: ThreeTypes.Vector3
  update: () => void
  addEventListener: (type: 'change', listener: () => void) => void
  removeEventListener: (type: 'change', listener: () => void) => void
  dispose: () => void
}

interface OrbitCtor {
  new (camera: ThreeTypes.Camera, element: HTMLElement): OrbitLike
}

type ThreeLib = typeof import('three')

/** 可以就地刷新几何的场景节点：deps 是它引用的点 id 列表 */
interface SceneNode {
  deps: string[]
  update: () => void
}

/** 文字 Sprite 句柄，支持原地换文字与移动位置（二面角数值会随拖动变化） */
interface TextSpriteHandle {
  sprite: ThreeTypes.Sprite
  setText: (text: string) => void
  setPosition: (pos: Vec3) => void
}

/** 拖动状态：所在平面已固定为「过该点、垂直于相机视线」的平面 */
interface DragState {
  id: string
  plane: ThreeTypes.Plane
  offset: ThreeTypes.Vector3
}

const hostEl = ref<HTMLDivElement | null>(null)
const error = ref('')
const ready = ref(false)

let lib: ThreeLib | null = null
let OrbitControls: OrbitCtor | null = null
let scene: ThreeTypes.Scene | null = null
let camera: ThreeTypes.PerspectiveCamera | null = null
let renderer: ThreeTypes.WebGLRenderer | null = null
let controls: OrbitLike | null = null
let raycaster: ThreeTypes.Raycaster | null = null
let buildToken = 0
let destroyed = false
let resizeObserver: ResizeObserver | null = null
let renderFrame = 0

/** 点位注册表：id → 顶点坐标（拖动时直接改这里的 Vector3，引用方再按需刷新） */
let pointIndex = new Map<string, ThreeTypes.Vector3>()
/** 依赖索引：点 id → 引用了它的场景节点 */
let nodesByDep = new Map<string, SceneNode[]>()
/** 不可见的拾取球，只参与 Raycaster 命中 */
let pickables: ThreeTypes.Mesh[] = []
let drag: DragState | null = null
/** 解绑鼠标交互监听 */
let detachInteraction: (() => void) | null = null

function boardHeight(): number {
  return props.spec.height ?? DEFAULT_HEIGHT
}

/** 按需渲染：把同一帧内的多次请求合并成一次绘制 */
function requestRender(): void {
  if (renderFrame) return
  renderFrame = window.requestAnimationFrame(() => {
    renderFrame = 0
    if (renderer && scene && camera) renderer.render(scene, camera)
  })
}

function disposeMaterial(material: ThreeTypes.Material): void {
  const map = (material as ThreeTypes.MeshBasicMaterial).map
  map?.dispose()
  material.dispose()
}

function disposeScene(): void {
  if (renderFrame) window.cancelAnimationFrame(renderFrame)
  renderFrame = 0
  detachInteraction?.()
  detachInteraction = null
  drag = null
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
  raycaster = null
  pickables = []
  nodesByDep = new Map()
  pointIndex = new Map()
  ready.value = false
}

/** 收集元素涉及的坐标点，用于计算包围盒与相机距离（引用坐标先解析成实际坐标） */
function elementPoints(element: Geometry3DElement, resolve: (coord: Coord) => Vec3): Vec3[] {
  switch (element.type) {
    case 'point':
      return [element.pos]
    case 'label':
      return [resolve(element.pos)]
    case 'segment':
      return [resolve(element.from), resolve(element.to)]
    case 'polygon':
      return element.points.map(resolve)
    case 'sphere': {
      const [x, y, z] = resolve(element.center)
      const r = element.radius
      return [resolve(element.center), [x + r, y, z], [x, y + r, z], [x, y, z + r]]
    }
    case 'cylinder':
    case 'cone': {
      const [x, y, z] = resolve(element.center)
      const r = element.radius
      return [
        resolve(element.center),
        [x, y + element.height, z],
        [x + r, y, z],
        [x, y, z + r],
      ]
    }
    case 'angle':
      return element.points
    case 'vector':
      return [resolve(element.from), resolve(element.to)]
    case 'dihedral':
      return element.points.map(resolve)
    default:
      return []
  }
}

/** 把坐标范围换算成「半边长」，作为相机距离与线宽的基准 */
function measure(
  elements: Geometry3DElement[],
  resolve: (coord: Coord) => Vec3,
): { center: Vec3; half: number } {
  const points = elements.flatMap((element) => elementPoints(element, resolve))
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
function makeTextSprite(
  text: string,
  pos: Vec3,
  color: string,
  sizeUnits: number,
): TextSpriteHandle {
  if (!lib) throw new Error('三维引擎尚未加载')
  const three = lib
  const ratio = 2
  const fontSize = 44
  const font = `bold ${fontSize}px "Times New Roman", "SimSun", serif`
  const meter = document.createElement('canvas').getContext('2d')
  if (!meter) throw new Error('当前浏览器不支持文字画布')
  meter.font = font
  const canvas = document.createElement('canvas')
  const texture = new three.CanvasTexture(canvas)
  texture.colorSpace = three.SRGBColorSpace
  const sprite = new three.Sprite(
    new three.SpriteMaterial({ map: texture, transparent: true, depthTest: false }),
  )
  sprite.position.set(pos[0], pos[1], pos[2])

  const draw = (value: string): void => {
    const width = Math.max(56, Math.ceil(meter.measureText(value).width) + 20)
    const height = fontSize + 18
    // 改 canvas 尺寸会重置 2D 上下文状态，这里每轮重新设置
    canvas.width = width * ratio
    canvas.height = height * ratio
    const context = canvas.getContext('2d')
    if (!context) throw new Error('当前浏览器不支持文字画布')
    context.scale(ratio, ratio)
    context.font = font
    context.textAlign = 'center'
    context.textBaseline = 'middle'
    context.fillStyle = color
    context.fillText(value, width / 2, height / 2)
    sprite.scale.set(sizeUnits * (width / height), sizeUnits, 1)
    texture.needsUpdate = true
  }
  draw(text)

  return {
    sprite,
    setText(value: string) {
      draw(value)
    },
    setPosition(next: Vec3) {
      sprite.position.set(next[0], next[1], next[2])
    },
  }
}

function renderScene(three: ThreeLib): void {
  if (!hostEl.value || !OrbitControls) return
  const elements = props.spec.elements

  // 1) 点位注册表：先把所有 point 解析成 Vector3，供字符串引用查表
  pointIndex = new Map()
  const ownKeys = new Map<Geometry3DElement, string>()
  elements.forEach((element, index) => {
    if (element.type !== 'point') return
    // 没有 id 的点用一个内部键占位，仍可拖动自身（只是无法被引用）
    const key = element.id ?? `@${index}`
    ownKeys.set(element, key)
    pointIndex.set(key, new three.Vector3(element.pos[0], element.pos[1], element.pos[2]))
  })

  const resolveVec = (coord: Coord): Vec3 => {
    if (typeof coord !== 'string') return coord
    const point = pointIndex.get(coord)
    if (!point) throw new Error(`引用的点「${coord}」不存在`)
    return [point.x, point.y, point.z]
  }
  const resolvePoint = (coord: Coord): ThreeTypes.Vector3 => {
    const [x, y, z] = resolveVec(coord)
    return new three.Vector3(x, y, z)
  }
  const coordDeps = (coords: Coord[]): string[] =>
    coords.filter((coord): coord is string => typeof coord === 'string')

  const { center, half } = measure(elements, resolveVec)
  const markerSize = Math.max(half * 0.024, 0.03)
  const labelSize = Math.max(half * 0.2, 0.24)
  const pickRadius = Math.max(half * 0.05, 0.18)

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

  nodesByDep = new Map()
  pickables = []
  const register = (deps: string[], update: () => void): void => {
    if (!deps.length) return
    const node: SceneNode = { deps, update }
    for (const dep of deps) {
      const list = nodesByDep.get(dep)
      if (list) list.push(node)
      else nodesByDep.set(dep, [node])
    }
  }

  for (const element of elements) {
    switch (element.type) {
      case 'point': {
        const key = ownKeys.get(element) ?? ''
        const origin = key ? pointIndex.get(key) : undefined
        if (!origin) break
        const dot = new three.Mesh(
          new three.SphereGeometry(markerSize, 16, 12),
          new three.MeshBasicMaterial({ color: element.color ?? PRIMARY }),
        )
        dot.position.copy(origin)
        dot.renderOrder = 1
        scene.add(dot)

        let label: TextSpriteHandle | null = null
        if (element.label) {
          // 标签往右上方挪一点，避免压住顶点小圆点
          label = makeTextSprite(
            element.label,
            [origin.x + labelSize * 0.55, origin.y + labelSize * 0.5, origin.z],
            INK,
            labelSize,
          )
          scene.add(label.sprite)
        }

        let pick: ThreeTypes.Mesh | null = null
        if (element.draggable && key) {
          // 拾取球不可见但参与 Raycaster；半径比圆点大，便于按中
          pick = new three.Mesh(
            new three.SphereGeometry(pickRadius, 12, 8),
            new three.MeshBasicMaterial({ visible: false }),
          )
          pick.position.copy(origin)
          pick.userData.geometry3dPointId = key
          scene.add(pick)
          pickables.push(pick)
        }

        register([key], () => {
          const pos = pointIndex.get(key)
          if (!pos) return
          dot.position.copy(pos)
          pick?.position.copy(pos)
          label?.setPosition([pos.x + labelSize * 0.55, pos.y + labelSize * 0.5, pos.z])
        })
        break
      }
      case 'segment': {
        const color = element.color ?? PRIMARY
        const line = element.dashed
          ? new three.Line(
              new three.BufferGeometry().setFromPoints([
                resolvePoint(element.from),
                resolvePoint(element.to),
              ]),
              new three.LineDashedMaterial({
                color,
                dashSize: half * 0.08,
                gapSize: half * 0.06,
              }),
            )
          : new three.Line(
              new three.BufferGeometry().setFromPoints([
                resolvePoint(element.from),
                resolvePoint(element.to),
              ]),
              new three.LineBasicMaterial({ color }),
            )
        if (element.dashed) line.computeLineDistances()
        scene.add(line)
        const deps = coordDeps([element.from, element.to])
        register(deps, () => {
          const previous = line.geometry
          line.geometry = new three.BufferGeometry().setFromPoints([
            resolvePoint(element.from),
            resolvePoint(element.to),
          ])
          previous.dispose()
          if (element.dashed) line.computeLineDistances()
        })
        break
      }
      case 'polygon': {
        if (element.points.length < 3) break
        const color = element.color ?? PRIMARY
        const deps = coordDeps(element.points)
        // 平面凸多边形按第一个顶点扇形三角化即可
        const fanPositions = (vertices: ThreeTypes.Vector3[]): number[] => {
          const positions: number[] = []
          for (let index = 1; index < vertices.length - 1; index += 1) {
            for (const vertex of [vertices[0], vertices[index], vertices[index + 1]]) {
              positions.push(vertex.x, vertex.y, vertex.z)
            }
          }
          return positions
        }
        const vertices = element.points.map(resolvePoint)
        const geometry = new three.BufferGeometry()
        geometry.setAttribute('position', new three.Float32BufferAttribute(fanPositions(vertices), 3))
        geometry.computeVertexNormals()
        const mesh = new three.Mesh(
          geometry,
          new three.MeshLambertMaterial({
            color,
            transparent: true,
            opacity: element.opacity ?? 0.12,
            side: three.DoubleSide,
            wireframe: element.wireframe ?? false,
            depthWrite: false,
          }),
        )
        scene.add(mesh)
        const outline = new three.Line(
          new three.BufferGeometry().setFromPoints([...vertices, vertices[0]]),
          new three.LineBasicMaterial({ color }),
        )
        scene.add(outline)
        register(deps, () => {
          const next = element.points.map(resolvePoint)
          const previousMesh = mesh.geometry
          const nextGeometry = new three.BufferGeometry()
          nextGeometry.setAttribute('position', new three.Float32BufferAttribute(fanPositions(next), 3))
          nextGeometry.computeVertexNormals()
          mesh.geometry = nextGeometry
          previousMesh.dispose()
          const previousOutline = outline.geometry
          outline.geometry = new three.BufferGeometry().setFromPoints([...next, next[0]])
          previousOutline.dispose()
        })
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
        sphere.position.copy(resolvePoint(element.center))
        scene.add(sphere)
        register(coordDeps([element.center]), () => {
          sphere.position.copy(resolvePoint(element.center))
        })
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
        const origin = resolvePoint(element.center)
        cylinder.position.set(origin.x, origin.y + element.height / 2, origin.z)
        scene.add(cylinder)
        register(coordDeps([element.center]), () => {
          const next = resolvePoint(element.center)
          cylinder.position.set(next.x, next.y + element.height / 2, next.z)
        })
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
        const origin = resolvePoint(element.center)
        cone.position.set(origin.x, origin.y + element.height / 2, origin.z)
        scene.add(cone)
        register(coordDeps([element.center]), () => {
          const next = resolvePoint(element.center)
          cone.position.set(next.x, next.y + element.height / 2, next.z)
        })
        break
      }
      case 'label': {
        const sprite = makeTextSprite(element.text, resolveVec(element.pos), INK, labelSize)
        scene.add(sprite.sprite)
        register(coordDeps([element.pos]), () => {
          sprite.setPosition(resolveVec(element.pos))
        })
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
          ).sprite,
        )
        break
      }
      case 'vector': {
        const from = resolvePoint(element.from)
        const to = resolvePoint(element.to)
        const color = element.color ?? ACCENT
        const length = to.distanceTo(from)
        if (length === 0) break
        const headLength = Math.min(length * 0.3, half * 0.2)
        const arrow = new three.ArrowHelper(
          to.clone().sub(from).normalize(),
          from,
          length,
          new three.Color(color).getHex(),
          headLength,
          headLength * 0.55,
        )
        scene.add(arrow)
        let caption: TextSpriteHandle | null = null
        if (element.label) {
          caption = makeTextSprite(
            element.label,
            [
              (from.x + to.x) / 2,
              (from.y + to.y) / 2 + labelSize * 0.4,
              (from.z + to.z) / 2,
            ],
            color,
            labelSize * 0.9,
          )
          scene.add(caption.sprite)
        }
        register(coordDeps([element.from, element.to]), () => {
          const start = resolvePoint(element.from)
          const end = resolvePoint(element.to)
          const span = end.distanceTo(start)
          if (span < 1e-6) {
            arrow.visible = false
            return
          }
          arrow.visible = true
          arrow.position.copy(start)
          arrow.setDirection(end.clone().sub(start).normalize())
          const head = Math.min(span * 0.3, half * 0.2)
          arrow.setLength(span, head, head * 0.55)
          caption?.setPosition([
            (start.x + end.x) / 2,
            (start.y + end.y) / 2 + labelSize * 0.4,
            (start.z + end.z) / 2,
          ])
        })
        break
      }
      case 'dihedral': {
        const [p, r, s, q] = element.points
        /** 计算二面角（0°—180°）与标签锚点：两点在棱 RS 法平面上的投影夹角即二面角 */
        const evaluate = (): { degrees: number; anchor: Vec3 } | null => {
          const apex = resolvePoint(p)
          const start = resolvePoint(r)
          const end = resolvePoint(s)
          const tail = resolvePoint(q)
          const axis = end.clone().sub(start)
          if (axis.length() < 1e-6) return null
          const unit = axis.clone().normalize()
          const armP = apex.clone().sub(start)
          armP.addScaledVector(unit, -armP.dot(unit))
          const armQ = tail.clone().sub(start)
          armQ.addScaledVector(unit, -armQ.dot(unit))
          if (armP.length() < 1e-6 || armQ.length() < 1e-6) return null
          const degrees = (armP.angleTo(armQ) * 180) / Math.PI
          const middle = start.clone().add(end).multiplyScalar(0.5)
          const bisector = armP.clone().normalize().add(armQ.clone().normalize())
          const direction =
            bisector.lengthSq() < 1e-9 ? armP.clone().normalize() : bisector.normalize()
          const offset = Math.min(armP.length(), armQ.length()) * 0.35
          const anchor = middle.addScaledVector(direction, offset)
          return { degrees, anchor: [anchor.x, anchor.y, anchor.z] }
        }
        const captionOf = (degrees: number): string =>
          element.label ? `${element.label} ${degrees.toFixed(1)}°` : `${degrees.toFixed(1)}°`
        const initial = evaluate()
        if (!initial) break
        const handle = makeTextSprite(
          captionOf(initial.degrees),
          initial.anchor,
          ACCENT,
          labelSize * 0.85,
        )
        scene.add(handle.sprite)
        register(coordDeps([p, r, s, q]), () => {
          const next = evaluate()
          if (!next) return
          handle.setText(captionOf(next.degrees))
          handle.setPosition(next.anchor)
        })
        break
      }
    }
  }

  controls = new OrbitControls(camera, renderer.domElement)
  controls.enablePan = false
  controls.enableZoom = true
  // 按需渲染：关掉阻尼，避免静止时还要跑动画循环
  controls.enableDamping = false
  controls.minDistance = half * 0.6
  controls.maxDistance = half * 12
  controls.target.set(center[0], center[1], center[2])
  controls.update()

  const canvas = renderer.domElement
  raycaster = new three.Raycaster()

  const onControlsChange = (): void => requestRender()
  controls.addEventListener('change', onControlsChange)

  /** 屏幕坐标 → 归一化设备坐标 */
  const pointerToNdc = (event: PointerEvent): ThreeTypes.Vector2 => {
    const rect = canvas.getBoundingClientRect()
    return new three.Vector2(
      ((event.clientX - rect.left) / Math.max(rect.width, 1)) * 2 - 1,
      -((event.clientY - rect.top) / Math.max(rect.height, 1)) * 2 + 1,
    )
  }

  /** 命中某个可拖动点的拾取球时返回它的注册表键 */
  const hitDraggable = (event: PointerEvent): string | null => {
    if (!raycaster || !camera || !pickables.length) return null
    raycaster.setFromCamera(pointerToNdc(event), camera)
    for (const hit of raycaster.intersectObjects(pickables, false)) {
      const id = hit.object.userData.geometry3dPointId
      if (typeof id === 'string') return id
    }
    return null
  }

  const handleDragMove = (event: PointerEvent): void => {
    if (!drag || !raycaster || !camera) return
    raycaster.setFromCamera(pointerToNdc(event), camera)
    const hit = new three.Vector3()
    if (!raycaster.ray.intersectPlane(drag.plane, hit)) return
    const target = pointIndex.get(drag.id)
    if (!target) return
    target.copy(hit.sub(drag.offset))
    for (const node of nodesByDep.get(drag.id) ?? []) node.update()
    requestRender()
  }

  const handleDragEnd = (): void => {
    if (!drag) return
    drag = null
    if (controls) controls.enabled = true
    canvas.style.cursor = ''
    window.removeEventListener('pointermove', handleDragMove)
    window.removeEventListener('pointerup', handleDragEnd)
    window.removeEventListener('pointercancel', handleDragEnd)
    requestRender()
  }

  const handlePointerDown = (event: PointerEvent): void => {
    if (event.button !== 0 || !raycaster || !camera) return
    const id = hitDraggable(event)
    if (!id) return
    const target = pointIndex.get(id)
    if (!target) return
    // 拖动平面：过该点、垂直于相机视线
    const normal = camera.getWorldDirection(new three.Vector3())
    const plane = new three.Plane().setFromNormalAndCoplanarPoint(normal, target)
    const grabbed = new three.Vector3()
    if (!raycaster.ray.intersectPlane(plane, grabbed)) return
    drag = { id, plane, offset: grabbed.sub(target.clone()) }
    if (controls) controls.enabled = false
    canvas.style.cursor = 'grabbing'
    // 阻止 OrbitControls 同时进入旋转状态（它在同一元素上监听 pointerdown）
    event.stopImmediatePropagation()
    event.preventDefault()
    window.addEventListener('pointermove', handleDragMove)
    window.addEventListener('pointerup', handleDragEnd)
    window.addEventListener('pointercancel', handleDragEnd)
  }

  const handleHover = (event: PointerEvent): void => {
    if (drag) return
    canvas.style.cursor = hitDraggable(event) ? 'grab' : ''
  }

  const handleLeave = (): void => {
    if (!drag) canvas.style.cursor = ''
  }

  canvas.addEventListener('pointerdown', handlePointerDown, true)
  canvas.addEventListener('pointermove', handleHover)
  canvas.addEventListener('pointerleave', handleLeave)

  detachInteraction = () => {
    canvas.removeEventListener('pointerdown', handlePointerDown, true)
    canvas.removeEventListener('pointermove', handleHover)
    canvas.removeEventListener('pointerleave', handleLeave)
    window.removeEventListener('pointermove', handleDragMove)
    window.removeEventListener('pointerup', handleDragEnd)
    window.removeEventListener('pointercancel', handleDragEnd)
    controls?.removeEventListener('change', onControlsChange)
  }

  requestRender()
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
  requestRender()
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
