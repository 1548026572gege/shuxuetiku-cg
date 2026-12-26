<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const nickname = ref('')
const busy = ref(false)
const error = ref('')

async function submit() {
  if (busy.value) return
  error.value = ''
  if (!username.value.trim() || !password.value) {
    error.value = '请填写用户名和密码'
    return
  }
  if (mode.value === 'register' && password.value.length < 6) {
    error.value = '密码至少 6 位'
    return
  }
  busy.value = true
  try {
    if (mode.value === 'login') {
      await auth.login(username.value.trim(), password.value)
    } else {
      await auth.register({
        username: username.value.trim(),
        password: password.value,
        nickname: nickname.value.trim() || undefined,
      })
    }
    const redirect = typeof route.query.redirect === 'string' ? route.query.redirect : '/'
    router.push(redirect.startsWith('/') ? redirect : '/')
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    busy.value = false
  }
}

function fillDemo() {
  mode.value = 'login'
  username.value = 'demo'
  password.value = 'demo123456'
}
</script>

<template>
  <div class="container page login-page">
    <div class="card card-pad login-card">
      <h1 class="login-title">{{ mode === 'login' ? '登录' : '注册' }}数学题库</h1>
      <p class="muted small">登录后可使用错题本、收藏、学习计划与在线作答判分</p>

      <div class="mode-tabs">
        <button type="button" :class="{ active: mode === 'login' }" @click="mode = 'login'">登录</button>
        <button type="button" :class="{ active: mode === 'register' }" @click="mode = 'register'">注册新账号</button>
      </div>

      <form class="login-form" @submit.prevent="submit">
        <div class="field">
          <label class="field-label" for="username">用户名</label>
          <input
            id="username"
            v-model="username"
            class="input"
            type="text"
            autocomplete="username"
            placeholder="3—32 位字母、数字或下划线"
          />
        </div>
        <div v-if="mode === 'register'" class="field">
          <label class="field-label" for="nickname">昵称（选填）</label>
          <input id="nickname" v-model="nickname" class="input" type="text" placeholder="默认与用户名相同" />
        </div>
        <div class="field">
          <label class="field-label" for="password">密码</label>
          <input
            id="password"
            v-model="password"
            class="input"
            type="password"
            autocomplete="current-password"
            placeholder="至少 6 位"
          />
        </div>

        <p v-if="error" class="error-text">{{ error }}</p>

        <button class="btn btn-primary submit-btn" type="submit" :disabled="busy">
          {{ busy ? '提交中…' : mode === 'login' ? '登录' : '注册并登录' }}
        </button>
      </form>

      <div class="demo-tip small">
        <span class="muted">演示账号（含示例错题与学习计划）：demo / demo123456</span>
        <button class="btn btn-ghost" type="button" @click="fillDemo">一键填入</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  display: flex;
  justify-content: center;
  padding-top: 48px;
}

.login-card {
  width: 100%;
  max-width: 420px;
}

.login-title {
  font-size: 24px;
  margin-bottom: 6px;
}

.mode-tabs {
  display: flex;
  gap: 6px;
  margin: 18px 0;
  padding: 4px;
  border-radius: var(--radius-md);
  background: var(--c-primary-soft);
}

.mode-tabs button {
  flex: 1;
  padding: 8px 0;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--c-ink-soft);
  font-size: 14px;
  cursor: pointer;
}

.mode-tabs button.active {
  background: #fff;
  color: var(--c-primary);
  font-weight: 600;
  box-shadow: 0 1px 4px rgba(31, 78, 121, 0.12);
}

.login-form {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.error-text {
  color: #c0392b;
  font-size: 13px;
}

.submit-btn {
  width: 100%;
  margin-top: 4px;
}

.demo-tip {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px dashed var(--c-line);
}

.btn-ghost {
  border: none;
  background: transparent;
  color: var(--c-primary);
  cursor: pointer;
  white-space: nowrap;
}
</style>
