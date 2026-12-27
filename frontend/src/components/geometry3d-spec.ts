/** 三维几何图形的数据规范（与后端 question.geometry3d 对应）。 */

/**
 * 三维坐标 [x, y, z]，单位为题目中的示意长度（一般取 1 个单位 ≈ 1 cm）。
 * y 轴竖直向上，x 轴向右，z 轴指向屏幕外（右手系，与 Three.js 默认一致）。
 */
export type Vec3 = [number, number, number]

/**
 * 可引用坐标：既可以直接写 [x, y, z]，也可以写字符串引用某个 `point` 元素的 `id`。
 * 引用写法让多条棱、面、球共用同一个顶点，顶点拖动时一起联动。
 */
export type Coord = Vec3 | string

/** 画板尺度：用于估算相机距离与线宽，缺省时按元素坐标自动计算 */
export interface Geometry3DBoundingBox {
  x: number
  y: number
  z: number
}

export interface Geometry3DSpec {
  /** 图形整体在三个方向上的尺度，缺省时按元素坐标自动计算 */
  boundingbox?: Geometry3DBoundingBox
  /** 是否显示坐标轴，默认 false */
  axis?: boolean
  /** 画板像素高度，默认 400 */
  height?: number
  elements: Geometry3DElement[]
}

/**
 * 三维元素：`id` 供其他元素用 `Coord` 字符串引用，可选。
 * 立体图形（圆柱、圆锥）的 `center` 指底面圆心，沿 +y 方向按 `height` 向上延伸。
 */
export type Geometry3DElement =
  | {
      type: 'point'
      id?: string
      pos: Vec3
      label?: string
      color?: string
      /** 为 true 时可用鼠标拖动该点，连带刷新引用它的棱、面、球、标签、向量与二面角，默认 false */
      draggable?: boolean
    }
  | { type: 'segment'; id?: string; from: Coord; to: Coord; dashed?: boolean; color?: string }
  | { type: 'polygon'; id?: string; points: Coord[]; color?: string; opacity?: number; wireframe?: boolean }
  | { type: 'sphere'; id?: string; center: Coord; radius: number; opacity?: number; wireframe?: boolean }
  | { type: 'cylinder'; id?: string; center: Coord; radius: number; height: number; opacity?: number; color?: string }
  | { type: 'cone'; id?: string; center: Coord; radius: number; height: number; color?: string }
  | { type: 'label'; id?: string; pos: Coord; text: string }
  /** 三点角（顶点为第二点），绘制小圆弧并标注角度数值 */
  | { type: 'angle'; id?: string; points: [Vec3, Vec3, Vec3] }
  /** 向量：从 from 指向 to 画箭头，`label` 显示在箭头中部旁侧 */
  | { type: 'vector'; id?: string; from: Coord; to: Coord; label?: string; color?: string }
  /**
   * 二面角：四点依次为 P、R、S、Q，表示面 PRS 与面 RSQ 沿棱 RS 所成的角，
   * 在 RS 中点靠近角内的一侧显示角度数值（0°—180°）；`label` 是数值前面的说明文字。
   */
  | { type: 'dihedral'; id?: string; points: [Coord, Coord, Coord, Coord]; label?: string }
