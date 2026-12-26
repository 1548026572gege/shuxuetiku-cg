/** 结构化几何图形的数据规范（与后端 question.geometry 对应）。 */

export interface GeometrySpec {
  /** JSXGraph 坐标范围 [左, 上, 右, 下]，默认 [-5, 5, 5, -5] */
  boundingbox?: [number, number, number, number]
  axis?: boolean
  /** 画板像素高度，默认 360 */
  height?: number
  elements: GeometryElement[]
}

export type GeometryElement =
  | {
      type: 'point'
      id: string
      coords: [number, number]
      label?: string
      fixed?: boolean
      hidden?: boolean
      color?: string
      size?: number
    }
  | { type: 'segment' | 'line' | 'arrow'; id?: string; from: string; to: string; color?: string; dash?: boolean; label?: string }
  | { type: 'circle'; id?: string; center: string; radius?: number; through?: string; color?: string }
  | { type: 'polygon'; id?: string; vertices: string[]; color?: string; fill?: string; opacity?: number }
  | { type: 'midpoint'; id: string; from: string; to: string; label?: string; hidden?: boolean }
  | { type: 'intersection'; id: string; of: [string, string]; label?: string; index?: number }
  | { type: 'slider'; id: string; min: number; max: number; initial: number; label?: string; position?: [number, number, number, number] }
  | { type: 'function'; id?: string; fn: string; params?: string[]; color?: string }
  | { type: 'text'; content: string; at: [number, number] }

const ALLOWED_FUNCTIONS = ['sin', 'cos', 'tan', 'sqrt', 'abs', 'log', 'exp', 'pow', 'min', 'max']

/** 把 fn 表达式（如 "a*x^2"）编译成可执行函数，仅允许白名单内的数学符号。 */
export function compileExpression(
  expression: string,
  params: string[],
): (x: number, ...args: number[]) => number {
  let js = expression
    .replace(/\^/g, '**')
    .replace(/\bpi\b/g, 'Math.PI')
    .replace(/\bln\s*\(/g, 'Math.log(')
  js = js.replace(new RegExp(`\\b(${ALLOWED_FUNCTIONS.join('|')})\\s*\\(`, 'g'), 'Math.$1(')

  const identifiers = js.match(/[A-Za-z_][A-Za-z0-9_]*/g) ?? []
  for (const name of identifiers) {
    const allowed =
      name === 'Math' || name === 'PI' || name === 'E' || name === 'x' ||
      ALLOWED_FUNCTIONS.includes(name) || params.includes(name)
    if (!allowed) throw new Error(`函数表达式包含不支持的符号：${name}`)
  }
  if (!/^[0-9A-Za-z_+\-*/().,\s]*$/.test(js)) {
    throw new Error('函数表达式包含非法字符')
  }
  return new Function('x', ...params, `return (${js});`) as (x: number, ...args: number[]) => number
}
