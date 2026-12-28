<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { api } from '../api'
import type { HomeOverview } from '../api/types'
import MathText from '../components/MathText.vue'

const data = ref<HomeOverview | null>(null)
const loading = ref(true)
const error = ref('')

const entries = [
  { to: '/questions', title: '题库检索', desc: '按年份、卷别、考点、难度多维筛选真题与母题', tag: '检索' },
  { to: '/knowledge', title: '知识体系', desc: '模块—章节—考点—题型四级结构，考情一目了然', tag: '结构' },
  { to: '/topics', title: '题型专题', desc: '按解题模型组织专题，识别信号与通用流程', tag: '专题' },
  { to: '/papers', title: '真题卷库', desc: '按年份与卷别整卷浏览，还原真实考试结构', tag: '真题' },
  { to: '/models', title: '母题变式', desc: '母题精讲、变式训练与真题验证形成题组闭环', tag: '迁移' },
  { to: '/wrong', title: '错题本', desc: '错因标注、间隔重做与变式巩固，直到真正掌握', tag: '复盘' },
]

onMounted(async () => {
  try {
    data.value = await api.getHome()
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div class="home">
    <section class="hero">
      <div class="container hero-inner">
        <div class="hero-copy">
          <span class="hero-eyebrow">1952 — 至今 · 高考数学真题库</span>
          <h1 class="hero-title">以真题为根，以母题为纲，<br />以变式为径，以反思成能力。</h1>
          <p class="hero-desc">
            结构化的题目、可追溯的考点、可迁移的方法、可复盘的错题。
            每道题都配有精确答案、分步解析、板书过程与总结反思。
          </p>
          <div class="hero-actions">
            <RouterLink to="/questions" class="btn btn-primary">开始刷题</RouterLink>
            <RouterLink to="/knowledge" class="btn">浏览知识体系</RouterLink>
          </div>
        </div>

        <aside class="countdown-card card">
          <p class="countdown-label">距下一届高考</p>
          <div class="countdown-value">
            <strong>{{ data?.countdown_days ?? '--' }}</strong>
            <span>天</span>
          </div>
          <div class="divider" />
          <dl class="countdown-stats">
            <div>
              <dt>题目总量</dt>
              <dd>{{ data?.question_total ?? '--' }}</dd>
            </div>
            <div>
              <dt>真题</dt>
              <dd>{{ data?.real_total ?? '--' }}</dd>
            </div>
            <div>
              <dt>考点</dt>
              <dd>{{ data?.kp_total ?? '--' }}</dd>
            </div>
            <div>
              <dt>试卷</dt>
              <dd>{{ data?.paper_total ?? '--' }}</dd>
            </div>
          </dl>
        </aside>
      </div>
    </section>

    <div class="container">
      <p v-if="error" class="empty">数据加载失败：{{ error }}（请确认后端服务已启动）</p>

      <section class="section daily" v-if="data?.daily_question">
        <div class="section-head">
          <h2 class="section-title">每日一题</h2>
          <RouterLink class="section-more" to="/questions">进入题库 →</RouterLink>
        </div>
        <article class="card card-pad daily-card">
          <div class="row wrap gap-8">
            <span class="chip chip-accent">每日一题</span>
            <span class="chip">{{ data.daily_question.origin }}</span>
            <span class="chip">{{ data.daily_question.type_label }}</span>
            <span class="chip">{{ data.daily_question.difficulty_label }}</span>
            <span class="spacer" />
            <span class="muted small">{{ data.daily_question.source_label }}</span>
          </div>
          <p class="daily-stem">
            <MathText :text="data.daily_question.stem" />
          </p>
          <div class="row wrap gap-8">
            <span v-if="data.daily_question.primary_kp" class="chip chip-primary">
              {{ data.daily_question.primary_kp.name }}
            </span>
            <span class="spacer" />
            <RouterLink class="btn btn-sm btn-primary" :to="`/questions/${data.daily_question.id}`">
              先思考，再看解析
            </RouterLink>
          </div>
        </article>
      </section>

      <section class="section" v-if="data">
        <div class="section-head">
          <h2 class="section-title">高频考点</h2>
          <RouterLink class="section-more" to="/knowledge">查看知识体系 →</RouterLink>
        </div>
        <div class="freq-grid">
          <RouterLink
            v-for="point in data.high_freq_points"
            :key="point.id"
            :to="`/questions?kp_id=${point.id}`"
            class="freq-item card"
          >
            <span class="freq-name">{{ point.name }}</span>
            <span class="freq-count">{{ point.question_count }} 题</span>
          </RouterLink>
        </div>
      </section>

      <section class="section" v-if="data">
        <div class="section-head">
          <h2 class="section-title">按模块进入</h2>
          <RouterLink class="section-more" to="/topics">题型专题 →</RouterLink>
        </div>
        <div class="module-cloud">
          <RouterLink
            v-for="moduleItem in data.modules"
            :key="moduleItem.id"
            :to="`/knowledge`"
            class="module-pill"
          >
            {{ moduleItem.name }}
            <span class="module-count">{{ moduleItem.question_count }}</span>
          </RouterLink>
        </div>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">学习入口</h2>
        </div>
        <div class="entry-grid">
          <RouterLink v-for="entry in entries" :key="entry.to" :to="entry.to" class="entry-card card">
            <span class="chip chip-primary entry-tag">{{ entry.tag }}</span>
            <h3 class="entry-title">{{ entry.title }}</h3>
            <p class="entry-desc">{{ entry.desc }}</p>
            <span class="entry-arrow">→</span>
          </RouterLink>
        </div>
      </section>

      <p v-if="loading" class="loading">正在加载首页数据…</p>
    </div>
  </div>
</template>

<style scoped>
.hero {
  padding: 58px 0 40px;
  border-bottom: 1px solid var(--c-line);
  background:
    linear-gradient(180deg, rgba(255, 255, 255, 0.7) 0%, rgba(245, 246, 248, 0) 100%),
    repeating-linear-gradient(90deg, transparent 0 47px, rgba(31, 78, 121, 0.045) 47px 48px),
    repeating-linear-gradient(0deg, transparent 0 47px, rgba(31, 78, 121, 0.045) 47px 48px);
}

.hero-inner {
  display: grid;
  grid-template-columns: minmax(0, 1.6fr) minmax(260px, 0.9fr);
  gap: 44px;
  align-items: center;
}

.hero-eyebrow {
  display: inline-block;
  font-size: 12px;
  letter-spacing: 0.22em;
  color: var(--c-accent);
  margin-bottom: 16px;
}

.hero-title {
  font-size: 40px;
  line-height: 1.4;
  letter-spacing: 0.02em;
  color: var(--c-ink);
}

.hero-desc {
  margin-top: 18px;
  max-width: 560px;
  color: var(--c-muted);
  line-height: 1.9;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 26px;
}

.countdown-card {
  padding: 24px 26px;
  background: linear-gradient(160deg, #ffffff 0%, #f4f8fc 100%);
  border-color: #dde7f1;
}

.countdown-label {
  font-size: 13px;
  color: var(--c-muted);
  letter-spacing: 0.08em;
}

.countdown-value {
  display: flex;
  align-items: baseline;
  gap: 6px;
  margin-top: 6px;
}

.countdown-value strong {
  font-family: var(--font-serif);
  font-size: 54px;
  line-height: 1;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.countdown-value span {
  color: var(--c-muted);
}

.countdown-stats {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
  gap: 12px 20px;
  margin: 0;
}

.countdown-stats dt {
  font-size: 12px;
  color: var(--c-muted);
}

.countdown-stats dd {
  margin: 0;
  font-size: 19px;
  font-family: var(--font-serif);
  color: var(--c-ink);
}

.daily-card {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.daily-stem {
  font-size: 16px;
  line-height: 1.9;
}

.freq-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: 12px;
}

.freq-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 14px 18px;
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.freq-item:hover {
  border-color: #c8d6e5;
  transform: translateY(-1px);
  box-shadow: var(--shadow-md);
}

.freq-name {
  font-size: 14px;
}

.freq-count {
  font-size: 12px;
  color: var(--c-accent);
}

.module-cloud {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.module-pill {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 16px;
  border-radius: 999px;
  border: 1px solid var(--c-line-strong);
  background: var(--c-surface);
  font-size: 14px;
  transition: all 0.18s ease;
}

.module-pill:hover {
  border-color: var(--c-primary);
  color: var(--c-primary);
  background: var(--c-primary-soft);
}

.module-count {
  font-size: 11px;
  color: var(--c-muted);
  background: #eef1f5;
  border-radius: 999px;
  padding: 0 7px;
}

.entry-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(250px, 1fr));
  gap: 14px;
}

.entry-card {
  position: relative;
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  transition: border-color 0.18s ease, transform 0.18s ease, box-shadow 0.18s ease;
}

.entry-card:hover {
  border-color: #c8d6e5;
  transform: translateY(-2px);
  box-shadow: var(--shadow-md);
}

.entry-tag {
  align-self: flex-start;
}

.entry-title {
  font-size: 18px;
}

.entry-desc {
  font-size: 13px;
  color: var(--c-muted);
  line-height: 1.8;
}

.entry-arrow {
  position: absolute;
  right: 20px;
  bottom: 16px;
  color: var(--c-accent);
  opacity: 0;
  transition: opacity 0.18s ease, transform 0.18s ease;
}

.entry-card:hover .entry-arrow {
  opacity: 1;
  transform: translateX(3px);
}

@media (max-width: 920px) {
  .hero-inner {
    grid-template-columns: 1fr;
  }

  .hero-title {
    font-size: 30px;
  }

  .countdown-card {
    max-width: 360px;
  }
}

@media (max-width: 480px) {
  /* 窄屏标题按屏幕宽度收缩，避免「以真题为根，以母题为纲」超出一行造成横向滚动 */
  .hero-title {
    font-size: 24px;
    line-height: 1.45;
  }

  .hero-actions {
    flex-wrap: wrap;
  }
}
</style>
