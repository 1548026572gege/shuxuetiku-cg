<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { MyBilling, PlanItem } from '../api/types'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()

const plans = ref<PlanItem[]>([])
// 未登录时保持 null，只展示套餐卡片
const billing = ref<MyBilling | null>(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeError = ref(false)
const busy = ref('')

// 每档套餐各自记住选择的月数，默认 1 个月
const months = ref<Record<string, number>>({})
const MONTH_OPTIONS = [1, 3, 6, 12]
const QUOTA_LABELS: Record<string, string> = { ai: 'AI 调用', export: '文档导出' }

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

function priceText(cents: number): string {
  if (cents === 0) return '¥0'
  const yuan = cents / 100
  return `¥${Number.isInteger(yuan) ? yuan : yuan.toFixed(2)}`
}

function monthCount(code: string): number {
  return months.value[code] ?? 1
}

function setMonths(code: string, count: number) {
  months.value[code] = count
}

// 额度占比：不限时进度条铺满，上限为 0 时保持空条
function quotaPercent(used: number, limit: number): string {
  if (limit < 0) return '100%'
  if (limit === 0) return '0%'
  return `${Math.min(100, Math.round((used / limit) * 100))}%`
}

function planQuotaChips(plan: PlanItem) {
  return Object.entries(plan.quotas ?? {}).map(([feature, limit]) => ({
    feature,
    text:
      limit < 0
        ? `${QUOTA_LABELS[feature] ?? feature}不限`
        : `${QUOTA_LABELS[feature] ?? feature} ${limit} 次/月`,
    // 额度偏紧（≤5 次）的档位标红，提醒高频用户升级
    cls: limit < 0 ? 'chip-green' : limit <= 5 ? 'chip-red' : 'chip-primary',
  }))
}

function isCurrent(plan: PlanItem): boolean {
  return !!billing.value && billing.value.plan.id === plan.id
}

function dateText(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

const expiresText = computed(() =>
  billing.value?.expires_at ? dateText(billing.value.expires_at) : '免费版长期有效',
)

async function load() {
  loading.value = true
  error.value = ''
  try {
    plans.value = await api.getPlans()
    if (auth.isLoggedIn) billing.value = await api.getMyBilling()
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

// 演示环境不接支付：确认后直接开通
async function subscribe(plan: PlanItem) {
  if (!auth.isLoggedIn || busy.value) return
  const count = monthCount(plan.code)
  if (!window.confirm(`演示环境不产生真实扣费，确认开通「${plan.name}」${count} 个月？`)) return
  busy.value = plan.code
  try {
    billing.value = await api.subscribePlan(plan.code, count)
    showNotice(`已开通「${plan.name}」${count} 个月（演示，不产生扣费）`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    busy.value = ''
  }
}

async function cancel() {
  if (!auth.isLoggedIn || busy.value) return
  if (!window.confirm('确认取消当前订阅？取消后立即回到免费版额度（演示）。')) return
  busy.value = 'cancel'
  try {
    billing.value = await api.cancelSubscription()
    showNotice('已取消订阅，当前回到免费版')
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    busy.value = ''
  }
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">套餐与额度</h1>
        <p class="page-subtitle">AI 批改、分步解析、变式生成与 LaTeX/PDF 导出按月计次，按需选择套餐</p>
        <p class="muted small">演示环境：不产生真实扣费，点击即开通</p>
      </div>
      <span v-if="auth.isLoggedIn && billing" class="muted small">
        当前套餐：{{ billing.plan.name }}
      </span>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <section v-if="auth.isLoggedIn && billing" class="card card-pad quota-card">
      <div class="quota-head">
        <div>
          <h2 class="quota-title">我的额度</h2>
          <p class="muted small">到期时间：{{ expiresText }}</p>
        </div>
        <button
          v-if="billing.subscription"
          class="btn btn-sm"
          type="button"
          :disabled="busy === 'cancel'"
          @click="cancel"
        >
          {{ busy === 'cancel' ? '取消中…' : '取消订阅' }}
        </button>
      </div>
      <div class="quota-grid">
        <div v-for="quota in billing.quotas" :key="quota.feature" class="quota-item">
          <div class="quota-line">
            <span class="quota-label">{{ quota.label }}</span>
            <span class="muted small">
              {{ quota.limit < 0 ? `已用 ${quota.used} 次` : `${quota.used}/${quota.limit}` }}
            </span>
          </div>
          <div class="quota-bar">
            <span
              class="quota-fill"
              :class="{ unlimited: quota.limit < 0 }"
              :style="{ width: quotaPercent(quota.used, quota.limit) }"
            ></span>
          </div>
          <p class="muted small">剩余 {{ quota.remaining < 0 ? '不限' : `${quota.remaining} 次` }}</p>
        </div>
      </div>
    </section>

    <section v-else-if="!auth.isLoggedIn" class="card card-pad login-tip">
      <p class="muted">登录后可查看自己的套餐与剩余额度。</p>
      <RouterLink class="btn btn-primary btn-sm" :to="{ path: '/login', query: { redirect: '/pricing' } }">
        去登录
      </RouterLink>
    </section>

    <p v-if="loading" class="loading">正在加载套餐…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>

    <section v-else class="plan-grid">
      <article
        v-for="plan in plans"
        :key="plan.code"
        class="card plan-card"
        :class="{ current: isCurrent(plan) }"
      >
        <header class="plan-head">
          <div class="plan-title-row">
            <h2 class="plan-name">{{ plan.name }}</h2>
            <span v-if="isCurrent(plan)" class="chip chip-green">当前套餐</span>
          </div>
          <p class="plan-price">
            <strong>{{ priceText(plan.price_cents) }}</strong>
            <span class="muted"> / 月</span>
          </p>
          <p class="muted small">{{ plan.period_days }} 天一个订阅周期</p>
        </header>

        <ul class="plan-features">
          <li v-for="feature in plan.features" :key="feature">{{ feature }}</li>
        </ul>

        <div class="plan-quotas">
          <span v-for="chip in planQuotaChips(plan)" :key="chip.feature" class="chip" :class="chip.cls">
            {{ chip.text }}
          </span>
        </div>

        <div class="plan-foot">
          <div class="month-picker">
            <button
              v-for="count in MONTH_OPTIONS"
              :key="count"
              class="month-btn"
              :class="{ active: monthCount(plan.code) === count }"
              type="button"
              @click="setMonths(plan.code, count)"
            >
              {{ count }} 个月
            </button>
          </div>
          <button
            v-if="!isCurrent(plan)"
            class="btn btn-primary btn-sm plan-btn"
            type="button"
            :disabled="!auth.isLoggedIn || busy === plan.code"
            @click="subscribe(plan)"
          >
            {{ !auth.isLoggedIn ? '登录后开通' : busy === plan.code ? '开通中…' : '开通' }}
          </button>
          <button v-else class="btn btn-sm plan-btn" type="button" disabled>当前套餐</button>
        </div>
      </article>
    </section>

    <p class="muted small foot-note">
      额度按自然月统计：AI 调用含批改、分步解析与变式生成；文档导出当前计入 LaTeX/PDF 编译。
    </p>
  </div>
</template>

<style scoped>
.notice {
  margin-bottom: 14px;
  padding: 10px 14px;
  border-radius: var(--radius-md);
  border: 1px solid #cfe3d6;
  background: #f1f8f3;
  color: #23663f;
  font-size: 13.5px;
}

.notice-error {
  border-color: #f2d3cf;
  background: #fdf3f2;
  color: #b23c26;
}

.quota-card {
  margin-bottom: 20px;
}

.quota-head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 14px;
}

.quota-title {
  font-size: 18px;
}

.quota-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 14px;
}

.quota-item {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 14px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fbfcfd;
}

.quota-line {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.quota-label {
  font-size: 13.5px;
  font-weight: 600;
  color: var(--c-ink-soft);
}

.quota-bar {
  height: 8px;
  border-radius: 999px;
  background: #eaeef3;
  overflow: hidden;
}

.quota-fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--c-primary) 0%, #3f76a6 100%);
}

.quota-fill.unlimited {
  background: linear-gradient(90deg, var(--c-green) 0%, #4f9a78 100%);
}

.login-tip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 20px;
}

.plan-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(270px, 1fr));
  gap: 16px;
}

.plan-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 22px 22px 18px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}

.plan-card.current {
  border-color: var(--c-primary);
  box-shadow: 0 8px 26px rgba(31, 78, 121, 0.14);
}

.plan-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
}

.plan-name {
  font-size: 20px;
}

.plan-price {
  margin-top: 6px;
  color: var(--c-ink);
}

.plan-price strong {
  font-family: var(--font-serif);
  font-size: 30px;
  color: var(--c-primary);
}

.plan-features {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13.5px;
  color: var(--c-ink-soft);
}

.plan-features li {
  position: relative;
  padding-left: 16px;
}

.plan-features li::before {
  content: "";
  position: absolute;
  left: 0;
  top: 9px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--c-accent);
}

.plan-quotas {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.plan-foot {
  margin-top: auto;
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.month-picker {
  display: flex;
  gap: 4px;
}

.month-btn {
  flex: 1;
  padding: 5px 4px;
  border: 1px solid var(--c-line-strong);
  border-radius: var(--radius-sm);
  background: var(--c-surface);
  color: var(--c-muted);
  font-size: 12.5px;
}

.month-btn.active {
  border-color: var(--c-primary);
  background: var(--c-primary-soft);
  color: var(--c-primary);
  font-weight: 600;
}

.plan-btn {
  width: 100%;
}

.foot-note {
  margin-top: 20px;
}
</style>
