<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { AiProvider, AiSetting, WalletInfo } from '../api/types'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()

const providers = ref<AiProvider[]>([])
const loading = ref(true)
const error = ref('')
const message = ref('')
const saving = ref(false)
const testing = ref(false)
const showKey = ref(false)

const form = ref({
  provider: 'deepseek',
  api_key: '',
  model: '',
  base_url: '',
  enabled: true,
})

// 已保存的配置（用于展示当前生效的模型与掩码 Key）
const saved = ref<AiSetting | null>(null)

// 当前版本与余额：读取失败时静默，不影响设置页主功能
const billing = ref<WalletInfo | null>(null)

// AI 分步解析单价（元/次），未开通时不展示
const analysisPrice = computed(
  () => billing.value?.items.find((item) => item.code === 'ai_analysis')?.price ?? null,
)

const isCustom = computed(() => form.value.provider === 'custom')
const currentProvider = computed(
  () => providers.value.find((item) => item.key === form.value.provider) ?? null,
)
const savedProviderName = computed(
  () => providers.value.find((item) => item.key === saved.value?.provider)?.name ?? saved.value?.provider ?? '',
)

// 点卡片即一键填入该家的默认 base_url 与模型
function pickProvider(item: AiProvider) {
  form.value.provider = item.key
  form.value.model = item.model
  form.value.base_url = item.base_url
  message.value = item.key === 'custom' ? '请手动填写 base_url 与模型名' : `已填入 ${item.name} 默认配置`
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    providers.value = await api.getAiProviders()
    if (auth.isLoggedIn) {
      const setting = await api.getAiSetting()
      saved.value = setting
      form.value.provider = setting.provider || 'deepseek'
      form.value.model = setting.model
      form.value.base_url = setting.base_url
      form.value.enabled = setting.enabled
      form.value.api_key = ''
      if (!setting.model && !setting.base_url) {
        const preset = providers.value.find((item) => item.key === setting.provider)
        if (preset) pickProvider(preset)
      }
      try {
        billing.value = await api.getMyBilling()
      } catch {
        billing.value = null
      }
    }
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!auth.isLoggedIn) return
  if (!form.value.model.trim()) {
    message.value = '请填写模型名'
    return
  }
  if (!form.value.base_url.trim()) {
    message.value = '请填写 base_url（到 /v1 为止）'
    return
  }
  saving.value = true
  message.value = ''
  try {
    saved.value = await api.saveAiSetting({
      provider: form.value.provider,
      api_key: form.value.api_key,
      model: form.value.model.trim(),
      base_url: form.value.base_url.trim(),
      enabled: form.value.enabled,
    })
    form.value.api_key = ''
    message.value = '配置已保存，可点「测试连接」验证'
  } catch (err) {
    message.value = (err as Error).message
  } finally {
    saving.value = false
  }
}

// 测试连接使用后端已保存的配置，所以改完表单要先保存
async function testConnection() {
  if (!auth.isLoggedIn) return
  testing.value = true
  message.value = ''
  try {
    const result = await api.testAiSetting()
    message.value = result.ok ? `测试通过：${result.message}` : `测试失败：${result.message}`
  } catch (err) {
    message.value = `测试失败：${(err as Error).message}`
  } finally {
    testing.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">AI 设置</h1>
        <p class="page-subtitle">填入自己的模型 API Key，解锁解答题 AI 批改</p>
      </div>
    </div>

    <p v-if="loading" class="loading">正在加载模型商信息…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>

    <template v-else>
      <div v-if="auth.isLoggedIn && billing" class="card card-pad quota-banner">
        <span class="chip chip-primary">当前版本：{{ billing.plan.name }}</span>
        <span class="muted small">余额 {{ billing.balance.toFixed(2) }} 元</span>
        <span v-if="analysisPrice !== null" class="muted small">
          AI 分步解析 {{ analysisPrice.toFixed(2) }} 元/次，按次从余额扣费
        </span>
        <span class="spacer"></span>
        <RouterLink class="quota-link" to="/pricing">查看套餐与充值</RouterLink>
      </div>

      <section v-if="!auth.isLoggedIn" class="card card-pad login-tip">
        <h2 class="mini-title">请先登录后配置</h2>
        <p class="muted small">
          API Key 按用户分别保存，需要登录后填写。
          <RouterLink class="login-link" to="/login">前往登录</RouterLink>
        </p>
      </section>

      <div class="section-head provider-head">
        <h2 class="section-title">选择模型商</h2>
        <span class="muted small">点卡片即自动填入默认地址与模型，无需手工核对</span>
      </div>

      <div class="provider-grid">
        <article
          v-for="item in providers"
          :key="item.key"
          class="provider-card card"
          :class="{ active: form.provider === item.key }"
          @click="pickProvider(item)"
        >
          <div class="row wrap gap-8 provider-title">
            <h3>{{ item.name }}</h3>
            <span v-if="form.provider === item.key" class="chip chip-primary">已选择</span>
          </div>
          <p class="muted small">{{ item.model || '需手动填写模型名' }}</p>
          <ol class="steps">
            <li v-for="step in item.steps" :key="step">{{ step }}</li>
          </ol>
          <a
            v-if="item.apply_url"
            class="btn btn-sm apply-link"
            :href="item.apply_url"
            target="_blank"
            rel="noopener"
            @click.stop
          >
            去申请 API Key
          </a>
        </article>
      </div>

      <section v-if="auth.isLoggedIn" class="section">
        <div class="section-head">
          <h2 class="section-title">配置</h2>
          <span v-if="saved?.api_key" class="chip chip-green">当前使用 {{ savedProviderName }} · {{ saved.model }}</span>
        </div>

        <div class="card card-pad form-card">
          <div class="field">
            <label class="field-label" for="ai-key">API Key</label>
            <div class="key-row">
              <input
                id="ai-key"
                v-model="form.api_key"
                class="input"
                :type="showKey ? 'text' : 'password'"
                :placeholder="saved?.api_key ? `已保存 ${saved.api_key}，留空表示不修改` : '粘贴模型商控制台里创建的 Key'"
                autocomplete="off"
              />
              <button class="btn btn-sm" type="button" @click="showKey = !showKey">
                {{ showKey ? '隐藏' : '显示' }}
              </button>
            </div>
          </div>

          <div class="field">
            <label class="field-label" for="ai-model">模型名</label>
            <input
              id="ai-model"
              v-model="form.model"
              class="input"
              type="text"
              :placeholder="currentProvider?.model || 'deepseek-chat'"
            />
          </div>

          <div class="field">
            <label class="field-label" for="ai-base">
              base_url{{ isCustom ? '（自定义必填）' : '' }}
            </label>
            <input
              id="ai-base"
              v-model="form.base_url"
              class="input"
              type="text"
              :placeholder="currentProvider?.base_url || 'https://your-host/v1'"
            />
          </div>

          <div class="row wrap gap-8 form-actions">
            <button class="btn" type="button" :disabled="testing" @click="testConnection">
              {{ testing ? '测试中…' : '测试连接' }}
            </button>
            <button class="btn btn-primary" type="button" :disabled="saving" @click="save">
              {{ saving ? '保存中…' : '保存配置' }}
            </button>
            <span v-if="message" class="notice small">{{ message }}</span>
          </div>

          <p class="muted small form-note">
            Key 只保存在本机数据库，不会上传第三方；批改时才会随请求发送到所选模型商。
            「测试连接」使用已保存的配置，修改后请先保存。
          </p>
        </div>
      </section>
    </template>
  </div>
</template>

<style scoped>
.quota-banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-bottom: 18px;
  padding: 12px 18px;
}

.quota-link {
  color: var(--c-primary);
  font-size: 13px;
}

.quota-link:hover {
  text-decoration: underline;
}

.provider-head {
  margin-top: 8px;
}

.provider-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
  gap: 14px;
}

.provider-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 18px 20px;
  cursor: pointer;
  transition: border-color 0.16s ease, transform 0.16s ease;
}

.provider-card:hover {
  border-color: #c8d6e5;
  transform: translateY(-1px);
}

.provider-card.active {
  border-color: var(--c-primary);
  box-shadow: 0 0 0 3px rgba(31, 78, 121, 0.1);
}

.provider-title h3 {
  font-size: 16px;
}

.steps {
  margin: 0;
  padding-left: 18px;
  font-size: 13px;
  line-height: 1.8;
  color: var(--c-ink-soft);
}

.apply-link {
  align-self: flex-start;
  margin-top: auto;
}

.login-tip {
  margin-bottom: 22px;
}

.login-tip .login-link {
  color: var(--c-primary);
  text-decoration: underline;
}

.mini-title {
  margin: 0 0 8px;
  font-size: 15px;
}

.form-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
  max-width: 720px;
}

.key-row {
  display: flex;
  gap: 8px;
}

.form-actions {
  padding-top: 4px;
}

.notice {
  color: var(--c-green);
}

.form-note {
  margin: 0;
  line-height: 1.7;
  padding-top: 8px;
  border-top: 1px dashed var(--c-line);
}
</style>
