import axios from 'axios'

export const http = axios.create({
  baseURL: '/api',
  timeout: 15000,
})

http.interceptors.response.use(
  (response) => response,
  (error) => {
    const detail = error?.response?.data?.detail
    return Promise.reject(new Error(typeof detail === 'string' ? detail : error.message))
  },
)
