// 后端地址配置：网页版走同源 /api，桌面端与 APK 需要显式指向服务器
export const API_BASE_KEY = 'shuxuetiku.apiBase'

// 打包成桌面端 / 安卓端时由构建变量 VITE_SHELL=1 标记
export const isNativeShell = import.meta.env.VITE_SHELL === '1'

const FALLBACK = (import.meta.env.VITE_API_BASE as string | undefined) || '/api'

export function getApiBase(): string {
  return localStorage.getItem(API_BASE_KEY) || FALLBACK
}

// 允许只填 host:port，自动补 http:// 与 /api 后缀
export function normalizeApiBase(value: string): string {
  let v = value.trim().replace(/\s+/g, '')
  if (!v) return FALLBACK
  if (!/^https?:\/\//i.test(v)) v = `http://${v}`
  v = v.replace(/\/+$/, '')
  if (!/\/api$/i.test(v)) v = `${v}/api`
  return v
}

export function setApiBase(value: string): string {
  const normalized = normalizeApiBase(value)
  localStorage.setItem(API_BASE_KEY, normalized)
  return normalized
}

export function hasApiBase(): boolean {
  return Boolean(localStorage.getItem(API_BASE_KEY))
}

export function clearApiBase(): void {
  localStorage.removeItem(API_BASE_KEY)
}

// 后端静态资源（题目配图、作答图片）以 /static、/uploads 开头，
// 桌面端与 APK 与后端不同源，需要补全为服务器地址
const ASSET_PREFIXES = ['/static/', '/uploads/']

export function assetUrl(path: string): string {
  if (!path.startsWith('/')) return path
  if (!ASSET_PREFIXES.some((prefix) => path.startsWith(prefix))) return path
  const base = getApiBase()
  if (base.startsWith('/')) return path
  return `${base.replace(/\/api\/?$/, '')}${path}`
}

// 递归补全响应体里的资源地址，避免每个取图组件各自拼前缀
export function rewriteAssets<T>(value: T): T {
  if (!isNativeShell) return value
  if (typeof value === 'string') return assetUrl(value) as unknown as T
  if (Array.isArray(value)) return value.map((item) => rewriteAssets(item)) as unknown as T
  if (value && typeof value === 'object') {
    const out: Record<string, unknown> = {}
    for (const [key, item] of Object.entries(value as Record<string, unknown>)) {
      out[key] = rewriteAssets(item)
    }
    return out as unknown as T
  }
  return value
}
