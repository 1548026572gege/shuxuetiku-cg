import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../api'
import { TOKEN_KEY } from '../api/client'
import type { AuthUser } from '../api/types'

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) ?? '')
  const user = ref<AuthUser | null>(null)
  const ready = ref(false)

  const isLoggedIn = computed(() => Boolean(token.value && user.value))

  function setSession(newToken: string, newUser: AuthUser) {
    token.value = newToken
    user.value = newUser
    localStorage.setItem(TOKEN_KEY, newToken)
  }

  function clearSession() {
    token.value = ''
    user.value = null
    localStorage.removeItem(TOKEN_KEY)
  }

  async function fetchMe() {
    if (!token.value) {
      ready.value = true
      return
    }
    try {
      user.value = await api.getMe()
    } catch {
      clearSession()
    } finally {
      ready.value = true
    }
  }

  async function login(username: string, password: string) {
    const result = await api.login(username, password)
    setSession(result.token, result.user)
  }

  async function register(payload: { username: string; password: string; nickname?: string }) {
    const result = await api.register(payload)
    setSession(result.token, result.user)
  }

  function logout() {
    clearSession()
  }

  return { token, user, ready, isLoggedIn, setSession, clearSession, fetchMe, login, register, logout }
})
