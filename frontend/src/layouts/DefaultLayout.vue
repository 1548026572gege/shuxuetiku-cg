<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { isNativeShell } from '../api/base'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const onExpired = () => auth.clearSession()
onMounted(() => window.addEventListener('auth:expired', onExpired))
onUnmounted(() => window.removeEventListener('auth:expired', onExpired))

function logout() {
  auth.logout()
  openMenu.value = null
  if (route.meta.requiresAuth) router.push('/')
}

// 一级入口直接展示，其余按主题收进下拉，避免入口多到需要横向滚动
const primaryItems = [
  { path: '/', label: '首页' },
  { path: '/questions', label: '题库检索' },
  { path: '/recommend', label: '智能推荐' },
]

const navGroups = [
  {
    label: '学习',
    items: [
      { path: '/knowledge', label: '知识体系' },
      { path: '/lessons', label: '专题课程' },
      { path: '/topics', label: '题型专题' },
      { path: '/papers', label: '真题卷库' },
      { path: '/models', label: '母题变式' },
      { path: '/tracing', label: '知识追踪' },
    ],
  },
  {
    label: '练习与规划',
    items: [
      { path: '/wrong', label: '错题本' },
      { path: '/favorites', label: '收藏' },
      { path: '/plan', label: '学习计划' },
      { path: '/answers/history', label: '作答历史' },
      { path: '/plan/weak-points', label: '薄弱点清单' },
      { path: '/assignments', label: '我的作业' },
    ],
  },
  {
    label: '教学',
    items: [
      { path: '/teacher', label: '教师工作台' },
      { path: '/grading', label: '教师批改' },
      { path: '/grading/students', label: '学生成绩' },
      { path: '/classes', label: '班级作业' },
      { path: '/schools', label: '校本题库' },
      { path: '/imports', label: '题目导入' },
      { path: '/quality', label: '质量看板' },
      { path: '/dashboard', label: '数据看板' },
    ],
  },
]

const accountItems = [
  { path: '/pricing', label: '套餐与额度' },
  { path: '/settings/ai', label: 'AI 设置' },
  // 桌面端与安卓端可修改后端地址，网页版不需要
  ...(isNativeShell ? [{ path: '/connect', label: '连接服务器' }] : []),
]

const navPaths = [...primaryItems, ...navGroups.flatMap((group) => group.items), ...accountItems].map(
  (item) => item.path,
)

function isActive(path: string): boolean {
  if (path === '/') return route.path === '/'
  // 命中多个前缀时取最长的一条，避免 /plan 与 /plan/weak-points 同时高亮
  const matched = navPaths
    .filter((item) => item !== '/' && (route.path === item || route.path.startsWith(`${item}/`)))
    .sort((a, b) => b.length - a.length)
  return matched[0] === path
}

const openMenu = ref<string | null>(null)

function toggle(label: string) {
  openMenu.value = openMenu.value === label ? null : label
}

// 点击空白处或按 Esc 收起下拉；不再用 mouseleave，避免划过按钮与菜单之间的空隙时被误关
function onDocumentClick(event: MouseEvent) {
  const target = event.target as HTMLElement | null
  if (!target?.closest('.nav-menu')) openMenu.value = null
}

function onKeydown(event: KeyboardEvent) {
  if (event.key === 'Escape') openMenu.value = null
}

onMounted(() => {
  document.addEventListener('click', onDocumentClick)
  document.addEventListener('keydown', onKeydown)
})

onUnmounted(() => {
  document.removeEventListener('click', onDocumentClick)
  document.removeEventListener('keydown', onKeydown)
})

// 路由变化后收起所有下拉，避免切换页面还悬着菜单
watch(
  () => route.fullPath,
  () => {
    openMenu.value = null
  },
)

function groupActive(label: string): boolean {
  const group = navGroups.find((item) => item.label === label)
  return group ? group.items.some((item) => isActive(item.path)) : false
}

const userLabel = computed(() => auth.user?.nickname || auth.user?.username || '')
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
            v-for="item in primaryItems"
            :key="item.path"
            :to="item.path"
            class="nav-link"
            :class="{ active: isActive(item.path) }"
          >
            {{ item.label }}
          </RouterLink>

          <div
            v-for="group in navGroups"
            :key="group.label"
            class="nav-menu"
            :class="{ open: openMenu === group.label }"
          >
            <button
              type="button"
              class="nav-link nav-trigger"
              :class="{ active: groupActive(group.label) }"
              :aria-expanded="openMenu === group.label"
              @click="toggle(group.label)"
            >
              {{ group.label }}
              <span class="caret" aria-hidden="true">▾</span>
            </button>
            <div class="nav-dropdown">
              <RouterLink
                v-for="item in group.items"
                :key="item.path"
                :to="item.path"
                class="nav-drop-item"
                :class="{ active: isActive(item.path) }"
              >
                {{ item.label }}
              </RouterLink>
            </div>
          </div>
        </nav>

        <div class="header-meta">
          <template v-if="auth.isLoggedIn">
            <div class="nav-menu account-menu" :class="{ open: openMenu === 'account' }">
              <button
                type="button"
                class="account-trigger"
                :aria-expanded="openMenu === 'account'"
                @click="toggle('account')"
              >
                <span class="chip">{{ userLabel }}</span>
                <span class="caret" aria-hidden="true">▾</span>
              </button>
              <div class="nav-dropdown nav-dropdown-right">
                <span class="dropdown-hint">目标 {{ auth.user?.target_score ?? 120 }} 分</span>
                <RouterLink
                  v-for="item in accountItems"
                  :key="item.path"
                  :to="item.path"
                  class="nav-drop-item"
                  :class="{ active: isActive(item.path) }"
                >
                  {{ item.label }}
                </RouterLink>
                <button class="nav-drop-item danger" type="button" @click="logout">退出登录</button>
              </div>
            </div>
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
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(10px);
  border-bottom: 1px solid var(--c-line);
}

.header-inner {
  display: flex;
  align-items: center;
  gap: 20px;
  min-height: 64px;
  padding: 8px 0;
}

.main-nav {
  display: flex;
  align-items: center;
  gap: 2px;
  flex: 1;
  min-width: 0;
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

.nav-link {
  position: relative;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 34px;
  padding: 8px 13px;
  font-size: 14px;
  color: var(--c-ink-soft);
  border: none;
  background: transparent;
  border-radius: var(--radius-sm);
  white-space: nowrap;
  cursor: pointer;
  transition: color 0.16s ease, background 0.16s ease;
}

.nav-link:hover,
.nav-menu.open .nav-trigger {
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

.caret {
  font-size: 10px;
  opacity: 0.65;
  transition: transform 0.16s ease;
}

.nav-menu {
  position: relative;
}

.nav-menu.open .caret {
  transform: rotate(180deg);
}

.nav-dropdown {
  position: absolute;
  top: calc(100% + 4px);
  left: 0;
  min-width: 168px;
  padding: 6px;
  display: none;
  flex-direction: column;
  background: #fff;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  box-shadow: 0 16px 32px rgba(24, 46, 71, 0.12);
}

/* 按钮与菜单之间的透明桥接区，保证鼠标移入菜单时不断开 */
.nav-dropdown::before {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  top: -8px;
  height: 8px;
}

.nav-menu.open .nav-dropdown,
.nav-menu:hover .nav-dropdown,
.nav-menu:focus-within .nav-dropdown {
  display: flex;
}

.nav-dropdown-right {
  left: auto;
  right: 0;
}

.nav-drop-item {
  display: block;
  width: 100%;
  padding: 8px 10px;
  text-align: left;
  border: none;
  background: transparent;
  font-size: 13px;
  color: var(--c-ink-soft);
  border-radius: var(--radius-sm);
  cursor: pointer;
}

.nav-drop-item:hover {
  color: var(--c-primary);
  background: var(--c-primary-soft);
}

.nav-drop-item.active {
  color: var(--c-primary);
  font-weight: 600;
  background: var(--c-primary-soft);
}

.nav-drop-item.danger {
  color: #b4432f;
}

.nav-drop-item.danger:hover {
  color: #b4432f;
  background: #fdf0ec;
}

.dropdown-hint {
  padding: 6px 10px 8px;
  font-size: 11px;
  color: var(--c-muted);
  border-bottom: 1px dashed var(--c-line);
  margin-bottom: 4px;
}

.header-meta {
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 8px;
}

.account-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 4px;
  border: none;
  background: transparent;
  cursor: pointer;
}

.account-menu .nav-dropdown {
  top: calc(100% + 8px);
}

.login-link {
  white-space: nowrap;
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

@media (max-width: 860px) {
  .header-inner {
    height: auto;
    flex-wrap: wrap;
    padding-top: 10px;
    padding-bottom: 8px;
    gap: 8px;
  }

  .main-nav {
    order: 3;
    width: 100%;
    overflow-x: auto;
    scrollbar-width: none;
  }

  .main-nav::-webkit-scrollbar {
    display: none;
  }
}
</style>
