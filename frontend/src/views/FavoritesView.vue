<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { FavoriteItem } from '../api/types'
import MathText from '../components/MathText.vue'

const items = ref<FavoriteItem[]>([])
const total = ref(0)
const keyword = ref('')
const loading = ref(true)
const error = ref('')
const notice = ref('')
const savingId = ref<number | null>(null)
const notes = ref<Record<number, string>>({})
// 页内二次确认，替代原生 window.confirm
const pendingRemoveId = ref<number | null>(null)

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.listFavorites({ keyword: keyword.value.trim() || undefined, page_size: 100 })
    items.value = data.items
    total.value = data.total
    notes.value = Object.fromEntries(data.items.map((item) => [item.id, item.note ?? '']))
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

async function saveNote(item: FavoriteItem) {
  if (savingId.value) return
  savingId.value = item.id
  notice.value = ''
  try {
    const updated = await api.updateFavorite(item.id, notes.value[item.id] ?? '')
    item.note = updated.note
    notice.value = `已保存「${item.question.code}」的笔记`
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    savingId.value = null
  }
}

async function remove(item: FavoriteItem) {
  pendingRemoveId.value = null
  await api.removeFavorite(item.id)
  await load()
}

onMounted(load)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">我的收藏</h1>
        <p class="page-subtitle">收藏的经典题与好题，可记录解题心得笔记</p>
      </div>
      <span class="muted small">共 {{ total }} 道</span>
    </div>

    <div class="search-bar card">
      <form class="search-form" @submit.prevent="load">
        <input v-model="keyword" class="input search-input" placeholder="搜索收藏题目的题干或考点" />
        <button class="btn btn-primary" type="submit">搜索</button>
      </form>
    </div>

    <p v-if="notice" class="notice">{{ notice }}</p>
    <p v-if="loading" class="loading">正在加载收藏…</p>
    <p v-else-if="error" class="empty">{{ error }}</p>
    <p v-else-if="!items.length" class="empty">还没有收藏题目，到题目详情页点击「☆ 收藏」即可加入</p>

    <div v-else class="fav-list">
      <article v-for="item in items" :key="item.id" class="card card-pad fav-card">
        <div class="fav-head">
          <span class="muted small">{{ item.question.code }}</span>
          <span class="chip">{{ item.question.type_label }}</span>
          <span v-if="item.question.primary_kp" class="chip chip-primary">{{ item.question.primary_kp.name }}</span>
          <span class="spacer" />
          <RouterLink class="detail-link" :to="`/questions/${item.question_id}`">查看题目 →</RouterLink>
        </div>
        <div class="fav-stem"><MathText :text="item.question.stem" /></div>
        <div class="note-editor">
          <label class="field-label" :for="`note-${item.id}`">我的笔记</label>
          <textarea
            :id="`note-${item.id}`"
            v-model="notes[item.id]"
            class="input note-input"
            rows="2"
            placeholder="记录思路、易错点或变式想法…"
          />
          <div class="row gap-8">
            <button
              class="btn btn-sm"
              type="button"
              :disabled="savingId === item.id"
              @click="saveNote(item)"
            >
              {{ savingId === item.id ? '保存中…' : '保存笔记' }}
            </button>
            <button
              v-if="pendingRemoveId !== item.id"
              class="btn btn-sm btn-ghost"
              type="button"
              @click="pendingRemoveId = item.id"
            >
              取消收藏
            </button>
            <template v-else>
              <span class="muted small">取消收藏后笔记一并删除，确定吗？</span>
              <button class="btn btn-sm btn-primary" type="button" @click="remove(item)">确认取消</button>
              <button class="btn btn-sm btn-ghost" type="button" @click="pendingRemoveId = null">再想想</button>
            </template>
          </div>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.search-bar {
  padding: 12px 16px;
  margin-bottom: 14px;
}

.search-form {
  display: flex;
  gap: 10px;
}

.search-input {
  flex: 1;
}

.notice {
  color: var(--c-primary);
  font-size: 13px;
  margin-bottom: 12px;
}

.fav-list {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.fav-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-bottom: 10px;
}

.fav-stem {
  font-size: 15px;
  line-height: 1.85;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.note-editor {
  margin-top: 12px;
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.note-input {
  resize: vertical;
  min-height: 52px;
}

.detail-link {
  color: var(--c-primary);
  font-size: 13px;
}
</style>
