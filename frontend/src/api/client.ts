import axios from 'axios'

export const TOKEN_KEY = 'shuxuetiku.token'

export const http = axios.create({
  baseURL: '/api',
  timeout: 15000,
})

http.interceptors.request.use((config) => {
  const token = localStorage.getItem(TOKEN_KEY)
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

http.interceptors.response.use(
  (response) => response,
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
