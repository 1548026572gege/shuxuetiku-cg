<script setup lang="ts">
import { computed, ref } from 'vue'
import axios from 'axios'
import { clearApiBase, getApiBase, hasApiBase, normalizeApiBase, setApiBase } from '../api/base'
import { TOKEN_KEY } from '../api/client'

const input = ref(hasApiBase() ? getApiBase() : '')
const testing = ref(false)
const message = ref('')
const messageOk = ref(false)

const preview = computed(() => (input.value.trim() ? normalizeApiBase(input.value) : ''))
const isFirstRun = computed(() => !hasApiBase())

async function test() {
  if (!preview.value) {
    message.value = '请先填写服务器地址'
    messageOk.value = false
    return
  }
  testing.value = true
  message.value = ''
  try {
    const { data } = await axios.get(`${preview.value}/billing/plans`, { timeout: 8000 })
    const count = Array.isArray(data?.plans) ? data.plans.length : 0
    message.value = `连接成功：返回 ${count} 个套餐版本`
    messageOk.value = true
  } catch (err) {
    message.value = `连接失败：${(err as Error).message}`
    messageOk.value = false
  } finally {
    testing.value = false
  }
}

function save() {
  if (!preview.value) {
    message.value = '请先填写服务器地址'
    messageOk.value = false
    return
  }
  const saved = setApiBase(input.value)
  input.value = saved
  // 切换服务器后旧令牌可能属于另一套数据，直接清掉重新登录
  localStorage.removeItem(TOKEN_KEY)
  window.location.href = '/'
}

function reset() {
  clearApiBase()
  window.location.reload()
}
</script>

<template>
  <div class="container page connect-page">
    <div class="card card-pad connect-card">
      <h1 class="title">连接服务器</h1>
      <p class="muted small">
        桌面端与手机端需要指定后端服务地址。手机与电脑在同一局域网时，填电脑的局域网 IP 与端口，
        例如 <code>192.168.1.5:8001</code>；只填 <code>host:port</code> 会自动补上
        <code>http://</code> 与 <code>/api</code>。
      </p>

      <label class="label" for="server">服务器地址</label>
      <input
        id="server"
        v-model="input"
        class="input"
        type="text"
        placeholder="192.168.1.5:8001 或 http://192.168.1.5:8001/api"
        autocomplete="off"
        @keyup.enter="test"
      />
      <p v-if="preview" class="muted small parsed">将使用：{{ preview }}</p>

      <div class="actions">
        <button class="btn" type="button" :disabled="testing" @click="test">
          {{ testing ? '测试中…' : '测试连接' }}
        </button>
        <button class="btn btn-primary" type="button" @click="save">保存并进入</button>
        <button v-if="!isFirstRun" class="btn btn-sm" type="button" @click="reset">恢复默认</button>
      </div>

      <p v-if="message" class="notice small" :class="{ ok: messageOk }">{{ message }}</p>

      <p class="muted small tip">
        提示：服务端需监听 0.0.0.0 才能被手机访问，例如
        <code>uvicorn app.main:app --host 0.0.0.0 --port 8001</code>，并放行防火墙 8001 端口。
      </p>
    </div>
  </div>
</template>

<style scoped>
.connect-page {
  display: flex;
  justify-content: center;
  padding-top: 40px;
}

.connect-card {
  width: 100%;
  max-width: 560px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.title {
  margin: 0;
  font-size: 20px;
}

.label {
  margin-top: 6px;
  font-size: 13px;
  color: var(--c-muted);
}

.parsed {
  margin: 0;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 6px;
}

.notice {
  margin: 0;
  color: #c0392b;
}

.notice.ok {
  color: var(--c-green);
}

.tip {
  margin: 4px 0 0;
  padding-top: 10px;
  border-top: 1px dashed var(--c-line);
  line-height: 1.7;
}

code {
  padding: 1px 4px;
  border-radius: 4px;
  background: #f1f4f8;
}
</style>
