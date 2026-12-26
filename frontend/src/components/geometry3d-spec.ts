/** 三维几何图形的数据规范（与后端 question.geometry3d 对应）。 */

/**
 * 三维坐标 [x, y, z]，单位为题目中的示意长度（一般取 1 个单位 ≈ 1 cm）。
 * y 轴竖直向上，x 轴向右，z 轴指向屏幕外（右手系，与 Three.js 默认一致）。
 */
export type Vec3 = [number, number, number]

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
 * 三维元素：坐标全部内联填写，`id` 只用于阅读与后续引用，可选。
 * 立体图形（圆柱、圆锥）的 `center` 指底面圆心，沿 +y 方向按 `height` 向上延伸。
 */
export type Geometry3DElement =
  | { type: 'point'; id?: string; pos: Vec3; label?: string; color?: string }
  | { type: 'segment'; id?: string; from: Vec3; to: Vec3; dashed?: boolean; color?: string }
  | { type: 'polygon'; id?: string; points: Vec3[]; color?: string; opacity?: number; wireframe?: boolean }
  | { type: 'sphere'; id?: string; center: Vec3; radius: number; opacity?: number; wireframe?: boolean }
  | { type: 'cylinder'; id?: string; center: Vec3; radius: number; height: number; opacity?: number; color?: string }
  | { type: 'cone'; id?: string; center: Vec3; radius: number; height: number; color?: string }
  | { type: 'label'; id?: string; pos: Vec3; text: string }
  /** 三点角（顶点为第二点），绘制小圆弧并标注角度数值 */
  | { type: 'angle'; id?: string; points: [Vec3, Vec3, Vec3] }
