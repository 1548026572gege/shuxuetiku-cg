<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type {
  WalletInfo,
  WalletLedgerEntry,
  WalletLedgerPage,
  WalletPlan,
  WalletPriceMatrixItem,
  WalletStatement,
} from '../api/types'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()

const plans = ref<WalletPlan[]>([])
const matrix = ref<WalletPriceMatrixItem[]>([])
const wallet = ref<WalletInfo | null>(null)
const ledger = ref<WalletLedgerPage | null>(null)
const statement = ref<WalletStatement | null>(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeError = ref(false)
const busy = ref('')

// 充值：预设金额 + 自定义
const RECHARGE_PRESETS = [10, 20, 50, 100, 500]
const rechargeAmount = ref(20)
const page = ref(1)
const pageSize = 10

const planCode = computed(() => wallet.value?.plan.code ?? '')
const ledgerTotalPages = computed(() =>
  ledger.value ? Math.max(1, Math.ceil(ledger.value.total / pageSize)) : 1,
)

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

function moneyText(value: number): string {
  return `¥${value.toFixed(2)}`
}

function priceText(value: number | null): string {
  if (value === null) return '—'
  return `¥${Number(value.toFixed(3))}`
}

function timeText(value: string | null): string {
  if (!value) return '—'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return '—'
  const pad = (num: number) => String(num).padStart(2, '0')
  return `${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

function amountClass(row: WalletLedgerEntry): string {
  if (row.entry_type === 'consume') return 'amount-out'
  return 'amount-in'
}

async function loadLedger(nextPage = 1) {
  if (!auth.isLoggedIn) return
  page.value = nextPage
  ledger.value = await api.getWalletLedger({ page: nextPage, page_size: pageSize })
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.getPlans()
    plans.value = data.plans
    matrix.value = data.items
    if (auth.isLoggedIn) {
      wallet.value = await api.getMyBilling()
      await loadLedger(1)
      try {
        statement.value = await api.getWalletStatement()
      } catch {
        statement.value = null
      }
    }
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function doRecharge() {
  if (!auth.isLoggedIn || busy.value) return
  const amount = Number(rechargeAmount.value)
  if (!Number.isFinite(amount) || amount <= 0) {
    showNotice('请输入大于 0 的充值金额', true)
    return
  }
  busy.value = 'recharge'
  try {
    wallet.value = await api.rechargeWallet(amount)
    await loadLedger(1)
    showNotice(`已充值 ${moneyText(amount)}（演示环境，不产生真实支付）`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    busy.value = ''
  }
}

async function switchPlan(plan: WalletPlan) {
  if (!auth.isLoggedIn || busy.value || plan.code === planCode.value) return
  if (!window.confirm(`确认切换到「${plan.name}」？切换后单价与余额提醒阈值按新版本执行。`)) return
  busy.value = plan.code
  try {
    wallet.value = await api.changeWalletPlan(plan.code)
    showNotice(`已切换到「${plan.name}」`)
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
        <h1 class="page-title">套餐与充值</h1>
        <p class="page-subtitle">
          四个版本统一按量计费：预充值、用多少扣多少，每笔消耗都记流水
        </p>
        <p class="muted small">演示环境：充值不接真实支付，仅用于体验扣费与账单</p>
      </div>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <section v-if="auth.isLoggedIn && wallet" class="wallet-grid">
      <article class="card card-pad wallet-card">
        <div class="wallet-head">
          <div>
            <p class="muted small">可用余额</p>
            <p class="wallet-balance">{{ moneyText(wallet.available) }}</p>
          </div>
          <span class="chip chip-primary">{{ wallet.plan.name }}</span>
        </div>
        <p class="muted small">{{ wallet.plan.tagline }}</p>
        <p v-if="wallet.low_balance" class="wallet-warn">
          余额已低于提醒阈值 {{ moneyText(wallet.threshold) }}，付费功能即将停用
        </p>
        <p v-if="wallet.daily_limit !== null" class="muted small">
          今日已调用 {{ wallet.daily_used }}/{{ wallet.daily_limit }} 次（测试版日限额）
        </p>
        <p v-else class="muted small">余额提醒阈值 {{ moneyText(wallet.threshold) }}</p>
      </article>

      <article class="card card-pad recharge-card">
        <h2 class="mini-title">充值</h2>
        <p v-if="!wallet.rechargeable" class="muted small">测试版不可充值，仅用于验收扣费链路。</p>
        <template v-else>
          <div class="preset-row">
            <button
              v-for="preset in RECHARGE_PRESETS"
              :key="preset"
              class="preset-btn"
              :class="{ active: rechargeAmount === preset }"
              type="button"
              @click="rechargeAmount = preset"
            >
              {{ preset }} 元
            </button>
          </div>
          <div class="recharge-row">
            <label class="muted small" for="recharge-amount">自定义</label>
            <input
              id="recharge-amount"
              v-model.number="rechargeAmount"
              class="input recharge-input"
              type="number"
              min="1"
              step="1"
            />
            <button class="btn btn-primary" type="button" :disabled="busy === 'recharge'" @click="doRecharge">
              {{ busy === 'recharge' ? '充值中…' : `充值 ${moneyText(Number(rechargeAmount) || 0)}` }}
            </button>
          </div>
          <p class="muted small">学生版最低 {{ moneyText(wallet.min_recharge) }}，学校版建议按合同预充。</p>
        </template>
      </article>

      <article class="card card-pad month-card">
        <h2 class="mini-title">本月账单</h2>
        <template v-if="statement">
          <dl class="bill-list">
            <div><dt>消费</dt><dd>{{ moneyText(statement.consumed) }}</dd></div>
            <div><dt>充值</dt><dd>{{ moneyText(statement.recharged) }}</dd></div>
            <div><dt>退回</dt><dd>{{ moneyText(statement.refunded) }}</dd></div>
            <div><dt>净变动</dt><dd>{{ moneyText(statement.net) }}</dd></div>
          </dl>
          <p class="muted small">{{ statement.month }} · 明细见下方流水</p>
        </template>
        <p v-else class="muted small">暂无账单数据</p>
      </article>
    </section>

    <section v-else-if="!auth.isLoggedIn" class="card card-pad login-tip">
      <p class="muted">登录后可查看余额、充值、切换版本并查看每笔扣费。</p>
      <RouterLink class="btn btn-primary btn-sm" :to="{ path: '/login', query: { redirect: '/pricing' } }">
        去登录
      </RouterLink>
    </section>

    <p v-if="loading" class="loading">正在加载套餐…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>

    <template v-else>
      <section class="plan-grid">
        <article
          v-for="plan in plans"
          :key="plan.code"
          class="card plan-card"
          :class="{ current: plan.code === planCode }"
        >
          <header>
            <div class="plan-title-row">
              <h2 class="plan-name">{{ plan.name }}</h2>
              <span v-if="plan.code === planCode" class="chip chip-green">当前版本</span>
            </div>
            <p class="muted small plan-tagline">{{ plan.tagline }}</p>
          </header>

          <div class="plan-meta">
            <span class="chip chip-primary">赠送 {{ moneyText(plan.gift) }}</span>
            <span class="chip">最低充 {{ moneyText(plan.min_recharge) }}</span>
            <span v-if="plan.daily_limit !== null" class="chip chip-red">日限 {{ plan.daily_limit }} 次</span>
          </div>

          <ul class="plan-features">
            <li v-for="feature in plan.features" :key="feature">{{ feature }}</li>
          </ul>

          <p class="muted small plan-price-note">
            {{ plan.items.length }} 个计费项，最高单价
            {{ moneyText(Math.max(...plan.items.map((item) => item.price))) }}/次
          </p>

          <button
            v-if="plan.code !== planCode"
            class="btn btn-sm plan-btn"
            type="button"
            :disabled="!auth.isLoggedIn || busy === plan.code"
            @click="switchPlan(plan)"
          >
            {{ !auth.isLoggedIn ? '登录后切换' : busy === plan.code ? '切换中…' : '切换到该版本' }}
          </button>
          <button v-else class="btn btn-sm plan-btn" type="button" disabled>当前版本</button>
        </article>
      </section>

      <section class="card card-pad matrix-card">
        <div class="section-head">
          <h2 class="section-title">计费单价明细</h2>
          <span class="muted small">单位：元；“—”表示该版本未开通</span>
        </div>
        <div class="table-wrap">
          <table class="data-table matrix-table">
            <thead>
              <tr>
                <th>计费项</th>
                <th>单位</th>
                <th v-for="plan in plans" :key="plan.code">{{ plan.name }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="item in matrix" :key="item.code">
                <td>
                  <span class="matrix-name">{{ item.name }}</span>
                  <span class="muted small"> {{ item.group }}</span>
                </td>
                <td class="muted">{{ item.unit }}</td>
                <td v-for="plan in plans" :key="plan.code" :class="{ muted: item.prices[plan.code] === null }">
                  {{ priceText(item.prices[plan.code]) }}
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section v-if="auth.isLoggedIn" class="card card-pad ledger-card">
        <div class="section-head">
          <h2 class="section-title">余额流水</h2>
          <span class="muted small">共 {{ ledger?.total ?? 0 }} 条，最新在前</span>
        </div>
        <p v-if="!ledger || ledger.items.length === 0" class="muted small">暂无流水记录</p>
        <template v-else>
          <div class="table-wrap">
            <table class="data-table">
              <thead>
                <tr>
                  <th>时间</th>
                  <th>类型</th>
                  <th>计费项</th>
                  <th>数量</th>
                  <th>单价</th>
                  <th>金额</th>
                  <th>余额</th>
                  <th>备注</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in ledger.items" :key="row.id">
                  <td class="muted">{{ timeText(row.created_at) }}</td>
                  <td>{{ row.entry_label }}</td>
                  <td>{{ row.item_name ?? '—' }}</td>
                  <td>{{ row.quantity }} {{ row.unit ?? '' }}</td>
                  <td>{{ priceText(row.unit_price) }}</td>
                  <td :class="amountClass(row)">
                    {{ row.amount > 0 ? '+' : '' }}{{ row.amount.toFixed(2) }}
                  </td>
                  <td>{{ row.balance_after.toFixed(2) }}</td>
                  <td class="muted note-cell">{{ row.note ?? '—' }}</td>
                </tr>
              </tbody>
            </table>
          </div>
          <div v-if="ledgerTotalPages > 1" class="pager">
            <button class="btn btn-sm" type="button" :disabled="page <= 1" @click="loadLedger(page - 1)">
              上一页
            </button>
            <span class="muted small">{{ page }} / {{ ledgerTotalPages }}</span>
            <button
              class="btn btn-sm"
              type="button"
              :disabled="page >= ledgerTotalPages"
              @click="loadLedger(page + 1)"
            >
              下一页
            </button>
          </div>
        </template>
      </section>

      <p class="muted small foot-note">
        免费功能：题库检索、做题判分、错题本、收藏与学习计划。按量计费：AI 解析 / 批改 / 变式、批量导入、
        试卷与答题卡导出等；调用失败会自动原额退回。余额为 0 时付费功能停用。
      </p>
    </template>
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

.wallet-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}

.wallet-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  margin-bottom: 6px;
}

.wallet-balance {
  font-family: var(--font-serif);
  font-size: 34px;
  color: var(--c-primary);
  line-height: 1.1;
}

.wallet-warn {
  margin-top: 8px;
  color: #b23c26;
  font-size: 13px;
}

.preset-row {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-bottom: 10px;
}

.preset-btn {
  padding: 5px 12px;
  border: 1px solid var(--c-line-strong);
  border-radius: var(--radius-sm);
  background: var(--c-surface);
  color: var(--c-muted);
  font-size: 12.5px;
}

.preset-btn.active {
  border-color: var(--c-primary);
  background: var(--c-primary-soft);
  color: var(--c-primary);
  font-weight: 600;
}

.recharge-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.recharge-input {
  width: 96px;
}

.bill-list {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 8px 14px;
  font-size: 13.5px;
}

.bill-list div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.bill-list dt {
  color: var(--c-muted);
}

.bill-list dd {
  font-weight: 600;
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
  grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
  gap: 16px;
  margin-bottom: 20px;
}

.plan-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 20px;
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

.plan-tagline {
  margin-top: 4px;
}

.plan-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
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

.plan-price-note {
  margin-top: auto;
}

.plan-btn {
  width: 100%;
}

.matrix-card,
.ledger-card {
  margin-bottom: 20px;
}

.matrix-name {
  font-weight: 600;
}

.table-wrap {
  overflow-x: auto;
}

.matrix-table td,
.matrix-table th {
  white-space: nowrap;
}

.amount-out {
  color: #b23c26;
  font-weight: 600;
}

.amount-in {
  color: #23663f;
  font-weight: 600;
}

.note-cell {
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.pager {
  display: flex;
  align-items: center;
  gap: 10px;
  justify-content: flex-end;
  margin-top: 12px;
}

.foot-note {
  margin-top: 8px;
}
</style>
