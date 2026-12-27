<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { SchoolSummary } from '../api/types'

const schools = ref<SchoolSummary[]>([])
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeError = ref(false)

// 建校表单
const name = ref('')
const creating = ref(false)

// 加入学校表单
const inviteCode = ref('')
const joining = ref(false)

function showNotice(text: string, isError = false) {
  notice.value = text
  noticeError.value = isError
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    schools.value = await api.getSchools()
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function createSchool() {
  if (creating.value) return
  if (!name.value.trim()) {
    showNotice('请先填写学校名称', true)
    return
  }
  creating.value = true
  try {
    const created = await api.createSchool({ name: name.value.trim() })
    schools.value = [created, ...schools.value]
    name.value = ''
    showNotice(`学校已创建，邀请码：${created.invite_code ?? ''}`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    creating.value = false
  }
}

async function joinSchool() {
  if (joining.value) return
  if (!inviteCode.value.trim()) {
    showNotice('请填写邀请码', true)
    return
  }
  joining.value = true
  try {
    const joined = await api.joinSchool(inviteCode.value.trim())
    inviteCode.value = ''
    await load()
    showNotice(`已加入：${joined.name}`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    joining.value = false
  }
}

// 邀请码点击复制，剪贴板不可用时退回手动选中
async function copyCode(code: string) {
  try {
    await navigator.clipboard.writeText(code)
    showNotice(`已复制邀请码：${code}`)
  } catch {
    showNotice(`邀请码：${code}（当前浏览器不支持自动复制）`, true)
  }
}

function roleLabel(role: string): string {
  return role === 'owner' ? '管理员' : '成员'
}

function formatTime(value: string): string {
  return value.replace('T', ' ').slice(0, 16)
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">校本题库</h1>
        <p class="page-subtitle">建校后把邀请码发给同校老师，成员即可查看本校私有题目</p>
        <p class="muted small">校本题从公共题库复制而来，只对本校成员可见；未登录只能看到公共题</p>
      </div>
      <span class="muted small">我参与的学校 {{ schools.length }} 所</span>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <section class="form-grid">
      <article class="card card-pad form-card">
        <h2 class="form-title">创建学校</h2>
        <div class="field">
          <label class="field-label">学校名称</label>
          <input v-model="name" class="input" type="text" maxlength="64" placeholder="例如：实验中学高三数学组" />
        </div>
        <button class="btn btn-primary" type="button" :disabled="creating" @click="createSchool">
          {{ creating ? '创建中…' : '创建并生成邀请码' }}
        </button>
      </article>

      <article class="card card-pad form-card">
        <h2 class="form-title">加入学校</h2>
        <div class="field">
          <label class="field-label">邀请码</label>
          <input
            v-model="inviteCode"
            class="input input-code"
            type="text"
            maxlength="8"
            placeholder="8 位大写字母数字"
          />
        </div>
        <button class="btn" type="button" :disabled="joining" @click="joinSchool">
          {{ joining ? '加入中…' : '加入学校' }}
        </button>
      </article>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">我的学校</h2>
        <span class="muted small">学校创建者视为「管理员」，可导入与删除校本题</span>
      </div>

      <p v-if="error" class="empty">加载失败：{{ error }}</p>
      <p v-else-if="loading" class="loading">正在加载学校…</p>

      <template v-else-if="schools.length">
        <div class="school-list">
          <article v-for="item in schools" :key="item.id" class="school-card card">
            <div class="row wrap gap-8">
              <strong class="school-name">{{ item.name }}</strong>
              <span class="chip" :class="item.role === 'owner' ? 'chip-primary' : 'chip-accent'">
                {{ roleLabel(item.role) }}
              </span>
              <span class="chip">成员 {{ item.member_count }}</span>
              <span class="chip">校本 {{ item.question_count }} 题</span>
              <span class="spacer" />
              <span class="muted small">建于 {{ formatTime(item.created_at) }}</span>
            </div>

            <p v-if="item.owner_name" class="muted small">创建者：{{ item.owner_name }}</p>

            <div class="row wrap gap-8 school-foot">
              <template v-if="item.invite_code">
                <span class="muted small">邀请码</span>
                <button class="code-btn" type="button" title="点击复制" @click="copyCode(item.invite_code)">
                  {{ item.invite_code }}
                </button>
              </template>
              <span class="spacer" />
              <RouterLink class="btn btn-sm btn-primary" :to="`/schools/${item.id}`">进入学校</RouterLink>
            </div>
          </article>
        </div>
      </template>

      <p v-else class="empty empty-card card">
        还没有学校。先在上方创建一所学校并把邀请码发给同校老师，或用收到的邀请码加入别人的学校。
      </p>
    </section>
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

.form-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
  gap: 14px;
}

.form-card {
  display: flex;
  flex-direction: column;
  gap: 12px;
  align-items: flex-start;
}

.form-title {
  font-size: 18px;
}

.form-card .field {
  width: 100%;
}

.input-code {
  letter-spacing: 0.18em;
  font-family: var(--font-mono);
  text-transform: uppercase;
}

.school-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.school-card {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.school-name {
  font-family: var(--font-serif);
  font-size: 17px;
  font-weight: 600;
}

.school-foot {
  padding-top: 10px;
  border-top: 1px dashed var(--c-line);
}

.code-btn {
  padding: 2px 10px;
  border-radius: 999px;
  border: 1px dashed var(--c-line-strong);
  background: var(--c-primary-soft);
  color: var(--c-primary);
  font-family: var(--font-mono);
  font-size: 13px;
  letter-spacing: 0.14em;
}

.code-btn:hover {
  border-color: var(--c-primary);
}

.empty-card {
  padding: 56px 24px;
}
</style>
