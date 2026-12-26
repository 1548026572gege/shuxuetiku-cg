<script setup lang="ts">
import { onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const onExpired = () => auth.clearSession()
onMounted(() => window.addEventListener('auth:expired', onExpired))
onUnmounted(() => window.removeEventListener('auth:expired', onExpired))

function logout() {
  auth.logout()
  if (route.meta.requiresAuth) router.push('/')
}

const nav = [
  { path: '/', label: '首页' },
  { path: '/questions', label: '题库检索' },
  { path: '/knowledge', label: '知识体系' },
  { path: '/topics', label: '题型专题' },
  { path: '/papers', label: '真题卷库' },
  { path: '/models', label: '母题变式' },
  { path: '/wrong', label: '错题本' },
  { path: '/teacher', label: '教师工作台' },
  { path: '/grading', label: '教师批改' },
  { path: '/favorites', label: '收藏' },
  { path: '/plan', label: '学习计划' },
  { path: '/settings/ai', label: 'AI 设置' },
]

function isActive(path: string): boolean {
  if (path === '/') return route.path === '/'
  return route.path === path || route.path.startsWith(`${path}/`)
}
</script>

<template>
  <div class="app-shell">
    <header class="site-header">
      <div class="container header-inner">
        <RouterLink to="/" class="brand">
          <span class="brand-mark">∑</span>
          <span class="brand-text">
            <strong>数学题库</strong>
            <small>以真题为根 · 以母题为纲</small>
          </span>
        </RouterLink>

        <nav class="main-nav">
          <RouterLink
            v-for="item in nav"
            :key="item.path"
            :to="item.path"
            class="nav-link"
            :class="{ active: isActive(item.path) }"
          >
            {{ item.label }}
          </RouterLink>
        </nav>

        <div class="header-meta">
          <template v-if="auth.isLoggedIn">
            <span class="chip">{{ auth.user?.nickname || auth.user?.username }}</span>
            <span class="chip chip-accent">目标 {{ auth.user?.target_score ?? 120 }} 分</span>
            <button class="logout-btn" type="button" @click="logout">退出</button>
          </template>
          <RouterLink v-else class="chip chip-primary login-link" to="/login">登录 / 注册</RouterLink>
        </div>
      </div>
    </header>

    <main class="site-main">
      <RouterView />
    </main>

    <footer class="site-footer">
      <div class="container footer-inner">
        <div class="footer-brand">
          <span class="brand-mark small">∑</span>
          <span>数学题库 · 高考真题与母题变式学习平台</span>
        </div>
        <p class="footer-note">
          题目内容持续校勘中，解析与板书均需通过双人审核后发布；AI 生成内容仅作辅助，须经教师审核。
        </p>
      </div>
    </footer>
  </div>
</template>

<style scoped>
.app-shell {
  display: flex;
  flex-direction: column;
  min-height: 100vh;
}

.site-header {
  position: sticky;
  top: 0;
  z-index: 20;
  background: rgba(255, 255, 255, 0.88);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--c-line);
}

.header-inner {
  display: flex;
  align-items: center;
  gap: 26px;
  height: 68px;
}

.brand {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-shrink: 0;
}

.brand-mark {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  border-radius: 10px;
  background: linear-gradient(140deg, var(--c-primary) 0%, #2f6a9d 100%);
  color: #fff;
  font-family: var(--font-serif);
  font-size: 22px;
  line-height: 1;
  box-shadow: 0 4px 12px rgba(31, 78, 121, 0.25);
}

.brand-mark.small {
  width: 26px;
  height: 26px;
  font-size: 15px;
  border-radius: 7px;
  box-shadow: none;
}

.brand-text {
  display: flex;
  flex-direction: column;
  line-height: 1.3;
}

.brand-text strong {
  font-family: var(--font-serif);
  font-size: 18px;
  letter-spacing: 0.04em;
}

.brand-text small {
  font-size: 11px;
  color: var(--c-muted);
  letter-spacing: 0.04em;
}

.main-nav {
  display: flex;
  align-items: center;
  gap: 2px;
  overflow-x: auto;
  scrollbar-width: none;
  flex: 1;
}

.main-nav::-webkit-scrollbar {
  display: none;
}

.nav-link {
  position: relative;
  padding: 8px 11px;
  font-size: 14px;
  color: var(--c-ink-soft);
  border-radius: var(--radius-sm);
  white-space: nowrap;
  transition: color 0.16s ease, background 0.16s ease;
}

.nav-link:hover {
  color: var(--c-primary);
  background: var(--c-primary-soft);
}

.nav-link.active {
  color: var(--c-primary);
  font-weight: 600;
}

.nav-link.active::after {
  content: "";
  position: absolute;
  left: 11px;
  right: 11px;
  bottom: 1px;
  height: 2px;
  border-radius: 1px;
  background: var(--c-accent);
}

.header-meta {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
}

.logout-btn {
  border: none;
  background: transparent;
  color: var(--c-muted);
  font-size: 13px;
  cursor: pointer;
  padding: 4px 6px;
}

.logout-btn:hover {
  color: var(--c-primary);
}

.site-main {
  flex: 1;
}

.site-footer {
  border-top: 1px solid var(--c-line);
  background: #fbfcfd;
  padding: 26px 0 32px;
}

.footer-inner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 24px;
  color: var(--c-muted);
  font-size: 13px;
}

.footer-brand {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--c-ink-soft);
}

.footer-note {
  flex: 1;
  min-width: 240px;
  font-size: 12px;
  line-height: 1.6;
}

@media (max-width: 1080px) {
  .header-meta {
    display: none;
  }
}

@media (max-width: 760px) {
  .header-inner {
    height: auto;
    flex-wrap: wrap;
    padding-top: 10px;
    padding-bottom: 6px;
    gap: 8px;
  }

  .main-nav {
    order: 3;
    width: 100%;
    padding-bottom: 4px;
  }
}
</style>
