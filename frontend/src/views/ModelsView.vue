<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { QuestionBrief } from '../api/types'
import QuestionCard from '../components/QuestionCard.vue'

const masters = ref<QuestionBrief[]>([])
const variants = ref<QuestionBrief[]>([])
const loading = ref(true)
const error = ref('')

const flow = [
  { title: '题型板块', desc: '按知识模块与方法聚类，确定要练的题型模型' },
  { title: '母题模型', desc: '标准样本 + 完整板书 + 方法总结，讲清一类问题' },
  { title: '变式训练', desc: '改变条件、结论、参数、情境，检验方法迁移' },
  { title: '真题验证', desc: '用真实高考题验证模型，标注年份、卷别与考频' },
]

onMounted(async () => {
  try {
    const [masterResult, variantResult] = await Promise.all([
      api.listQuestions({ origin: '母题', page_size: 24 }),
      api.listQuestions({ origin: '变式', page_size: 24 }),
    ])
    masters.value = masterResult.items
    variants.value = variantResult.items
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">母题变式</h1>
        <p class="page-subtitle">以母题为中心组织题组：做一道母题，通一类问题，再用真题验证</p>
      </div>
      <span class="muted small">{{ masters.length }} 道母题 · {{ variants.length }} 道变式</span>
    </div>

    <section class="flow card">
      <div v-for="(step, index) in flow" :key="step.title" class="flow-step">
        <span class="flow-index">{{ index + 1 }}</span>
        <div>
          <h3 class="flow-title">{{ step.title }}</h3>
          <p class="flow-desc">{{ step.desc }}</p>
        </div>
        <span v-if="index < flow.length - 1" class="flow-arrow">→</span>
      </div>
    </section>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在加载母题…</p>

    <template v-else>
      <section class="section">
        <div class="section-head">
          <h2 class="section-title">母题模型</h2>
          <RouterLink class="section-more" to="/questions?origin=母题">查看全部母题 →</RouterLink>
        </div>
        <div class="model-list">
          <QuestionCard v-for="question in masters" :key="question.id" :question="question" />
        </div>
        <p v-if="!masters.length" class="empty">暂无母题数据</p>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">配套变式</h2>
          <RouterLink class="section-more" to="/questions?origin=变式">查看全部变式 →</RouterLink>
        </div>
        <div class="model-list">
          <QuestionCard v-for="question in variants" :key="question.id" :question="question" />
        </div>
        <p v-if="!variants.length" class="empty">暂无变式数据</p>
      </section>

      <p class="tip small muted">
        提示：打开任意母题详情页，可在“母题 · 变式 · 真题关联”区域看到该母题的全部变式与对应变化点。
      </p>
    </template>
  </div>
</template>

<style scoped>
.flow {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  gap: 8px;
  padding: 20px 22px;
  background: linear-gradient(140deg, #f8fbfe 0%, #ffffff 55%);
  border-color: #dde7f1;
}

.flow-step {
  position: relative;
  display: flex;
  gap: 12px;
  padding-right: 14px;
}

.flow-index {
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--c-primary);
  color: #fff;
  font-size: 13px;
  flex-shrink: 0;
}

.flow-title {
  font-size: 15px;
  margin-bottom: 4px;
}

.flow-desc {
  font-size: 12.5px;
  color: var(--c-muted);
  line-height: 1.7;
}

.flow-arrow {
  position: absolute;
  right: 0;
  top: 2px;
  color: var(--c-line-strong);
}

.model-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(340px, 1fr));
  gap: 12px;
}

.tip {
  margin-top: 24px;
  padding: 12px 16px;
  border-left: 3px solid var(--c-line-strong);
  background: #fafbfc;
}

@media (max-width: 760px) {
  .model-list {
    grid-template-columns: 1fr;
  }
}
</style>
