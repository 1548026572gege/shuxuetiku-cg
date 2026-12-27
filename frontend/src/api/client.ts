import axios from 'axios'
import { getApiBase, rewriteAssets } from './base'

export const TOKEN_KEY = 'shuxuetiku.token'

export const http = axios.create({
  baseURL: '/api',
  timeout: 15000,
})

http.interceptors.request.use((config) => {
  // 每次请求读取，切换服务器地址后无需刷新页面
  config.baseURL = getApiBase()
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

http.interceptors.response.use(
  (response) => {
    // 壳内（桌面/安卓）补全配图与作答图片地址
    response.data = rewriteAssets(response.data)
    return response
  },
  (error) => {
    if (error?.response?.status === 401) {
      // 令牌缺失或过期：清理本地会话，并通知store同步状态
      localStorage.removeItem(TOKEN_KEY)
      window.dispatchEvent(new CustomEvent('auth:expired'))
    }
    const detail = error?.response?.data?.detail
    return Promise.reject(new Error(typeof detail === 'string' ? detail : error.message))
  },
)
