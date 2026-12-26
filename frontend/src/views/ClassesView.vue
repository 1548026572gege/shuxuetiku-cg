<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { ClassSummary } from '../api/types'

const classes = ref<ClassSummary[]>([])
const loading = ref(true)
const error = ref('')
const notice = ref('')
const noticeError = ref(false)

// 建班表单
const name = ref('')
const description = ref('')
const creating = ref(false)

// 加入班级表单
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
    classes.value = await api.getClasses()
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function createClass() {
  if (creating.value) return
  if (!name.value.trim()) {
    showNotice('请先填写班级名称', true)
    return
  }
  creating.value = true
  try {
    const created = await api.createClass({
      name: name.value.trim(),
      description: description.value.trim() || null,
    })
    classes.value = [created, ...classes.value]
    name.value = ''
    description.value = ''
    showNotice(`班级已创建，邀请码：${created.invite_code ?? ''}`)
  } catch (err) {
    showNotice((err as Error).message, true)
  } finally {
    creating.value = false
  }
}

async function joinClass() {
  if (joining.value) return
  if (!inviteCode.value.trim()) {
    showNotice('请填写邀请码', true)
    return
  }
  joining.value = true
  try {
    const joined = await api.joinClass(inviteCode.value.trim())
    inviteCode.value = ''
    await load()
    showNotice(`已加入班级：${joined.name}`)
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
  return role === 'owner' ? '老师' : '学生'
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
        <h1 class="page-title">班级作业</h1>
        <p class="page-subtitle">建班后把邀请码发给学生，学生加入即可看到作业并标记完成</p>
        <p class="muted small">演示环境不区分角色：任何登录用户都能建班、布置作业、加入别人的班</p>
      </div>
      <span class="muted small">我参与的班级 {{ classes.length }} 个</span>
    </div>

    <p v-if="notice" class="notice" :class="{ 'notice-error': noticeError }">{{ notice }}</p>

    <section class="form-grid">
      <article class="card card-pad form-card">
        <h2 class="form-title">创建班级</h2>
        <div class="field">
          <label class="field-label">班级名称</label>
          <input v-model="name" class="input" type="text" maxlength="64" placeholder="例如：高三（2）班" />
        </div>
        <div class="field">
          <label class="field-label">班级简介（选填）</label>
          <input v-model="description" class="input" type="text" maxlength="255" placeholder="一句话说明，例如：一轮复习同步作业" />
        </div>
        <button class="btn btn-primary" type="button" :disabled="creating" @click="createClass">
          {{ creating ? '创建中…' : '创建并生成邀请码' }}
        </button>
      </article>

      <article class="card card-pad form-card">
        <h2 class="form-title">加入班级</h2>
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
        <button class="btn" type="button" :disabled="joining" @click="joinClass">
          {{ joining ? '加入中…' : '加入班级' }}
        </button>
      </article>
    </section>

    <section class="section">
      <div class="section-head">
        <h2 class="section-title">我的班级</h2>
        <span class="muted small">班级创建者视为「老师」，可布置作业</span>
      </div>

      <p v-if="error" class="empty">加载失败：{{ error }}</p>
      <p v-else-if="loading" class="loading">正在加载班级…</p>

      <template v-else-if="classes.length">
        <div class="class-list">
          <article v-for="item in classes" :key="item.id" class="class-card card">
            <div class="row wrap gap-8">
              <strong class="class-name">{{ item.name }}</strong>
              <span class="chip" :class="item.role === 'owner' ? 'chip-primary' : 'chip-accent'">
                {{ roleLabel(item.role) }}
              </span>
              <span class="chip">成员 {{ item.member_count }}</span>
              <span class="chip">作业 {{ item.assignment_count }}</span>
              <span class="spacer" />
              <span class="muted small">建于 {{ formatTime(item.created_at) }}</span>
            </div>

            <p v-if="item.description" class="muted small">{{ item.description }}</p>
            <p v-if="item.owner_name" class="muted small">创建者：{{ item.owner_name }}</p>

            <div class="row wrap gap-8 class-foot">
              <template v-if="item.invite_code">
                <span class="muted small">邀请码</span>
                <button class="code-btn" type="button" title="点击复制" @click="copyCode(item.invite_code)">
                  {{ item.invite_code }}
                </button>
              </template>
              <span v-else class="muted small">邀请码仅创建者可见</span>
              <span class="spacer" />
              <RouterLink class="btn btn-sm btn-primary" :to="`/classes/${item.id}`">进入班级</RouterLink>
            </div>
          </article>
        </div>
      </template>

      <p v-else class="empty empty-card card">
        还没有班级。先在上方创建一个班级并把邀请码发给学生，或用收到的邀请码加入别人的班。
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

.class-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.class-card {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.class-name {
  font-family: var(--font-serif);
  font-size: 17px;
  font-weight: 600;
}

.class-foot {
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
