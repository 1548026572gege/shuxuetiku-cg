<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import type { ExamResult, RealPaperDetail, RealPaperQuestion } from '../api/types'
import MathText from '../components/MathText.vue'

const route = useRoute()
const year = Number(route.query.year)
const paperName = String(route.query.paper ?? '')

const paper = ref<RealPaperDetail | null>(null)
const loading = ref(true)
const error = ref('')
const started = ref(false)
const submitting = ref(false)
const result = ref<ExamResult | null>(null)

const minutes = ref(120)
const remaining = ref(0)
const answers = ref<Record<number, string>>({})
const multiSelected = ref<Record<number, string[]>>({})
let timer: number | undefined

interface FlatQuestion {
  question: RealPaperQuestion
  number: number
}

const flatQuestions = computed<FlatQuestion[]>(() => {
  let index = 0
  return (paper.value?.sections ?? []).flatMap((section) =>
    section.items.map((question) => ({ question, number: ++index })),
  )
})

const answeredCount = computed(
  () => Object.values(answers.value).filter((value) => value.trim()).length,
)

const unansweredCount = computed(() => flatQuestions.value.length - answeredCount.value)

// 页内二次确认，替代原生 window.confirm
const confirmOpen = ref(false)

const countdown = computed(() => {
  const total = Math.max(0, remaining.value)
  const h = Math.floor(total / 3600)
  const m = Math.floor((total % 3600) / 60)
  const s = total % 60
  return `${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
})

const resultMap = computed(() => {
  const map = new Map<number, ExamResult['results'][number]>()
  for (const item of result.value?.results ?? []) map.set(item.question_id, item)
  return map
})

function displayStem(question: RealPaperQuestion): string {
  return question.figure_urls?.length ? question.stem.replace(/\s*（配图见原卷）\s*$/, '') : question.stem
}

function choose(question: RealPaperQuestion, key: string) {
  if (result.value) return
  if (question.question_type === 2) {
    const current = multiSelected.value[question.id] ?? []
    multiSelected.value[question.id] = current.includes(key)
      ? current.filter((item) => item !== key)
      : [...current, key].sort()
    answers.value[question.id] = multiSelected.value[question.id].join('')
  } else {
    answers.value[question.id] = key
  }
}

function start() {
  started.value = true
  remaining.value = minutes.value * 60
  timer = window.setInterval(() => {
    remaining.value -= 1
    if (remaining.value <= 0) {
      window.clearInterval(timer)
      submit(true)
    }
  }, 1000)
}

async function submit(auto = false) {
  if (submitting.value || result.value) return
  if (!auto && unansweredCount.value > 0) {
    confirmOpen.value = true
    return
  }
  confirmOpen.value = false
  submitting.value = true
  window.clearInterval(timer)
  try {
    const payload = {
      year,
      paper: paperName,
      duration: minutes.value * 60 - Math.max(0, remaining.value),
      answers: Object.entries(answers.value)
        .filter(([, value]) => value.trim())
        .map(([id, value]) => ({ question_id: Number(id), answer: value })),
    }
    result.value = await api.submitExam(payload)
    window.scrollTo({ top: 0 })
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    submitting.value = false
  }
}

onMounted(async () => {
  if (!year || !paperName) {
    error.value = '缺少试卷参数'
    loading.value = false
    return
  }
  try {
    paper.value = await api.getRealPaper(year, paperName)
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
})

onUnmounted(() => window.clearInterval(timer))
</script>

<template>
  <div class="container page">
    <nav class="breadcrumb small">
      <RouterLink to="/papers">真题卷库</RouterLink>
      <span class="sep">/</span>
      <RouterLink :to="`/papers/real?year=${year}&paper=${encodeURIComponent(paperName)}`">整卷预览</RouterLink>
      <span class="sep">/</span>
      <span>限时模拟</span>
    </nav>

    <p v-if="loading" class="loading">正在加载试卷…</p>
    <p v-else-if="error" class="empty">{{ error }}</p>

    <template v-else-if="paper">
      <section v-if="!started" class="card card-pad intro">
        <h1 class="intro-title">{{ paper.title }}</h1>
        <p class="muted">
          共 {{ paper.question_count }} 题。客观题（选择、填空）交卷后自动判分，每题 5 分；解答题不自动计分，可对照答案自行订正。
          答错的题目会自动收录到错题本。
        </p>
        <div class="intro-options">
          <label class="field-label" for="minutes">考试时长</label>
          <select id="minutes" v-model.number="minutes" class="select minutes-select">
            <option :value="60">60 分钟</option>
            <option :value="90">90 分钟</option>
            <option :value="120">120 分钟（高考标准）</option>
            <option :value="150">150 分钟</option>
          </select>
          <button class="btn btn-primary" type="button" @click="start">开始答题</button>
        </div>
      </section>

      <template v-else>
        <div class="exam-bar" :class="{ urgent: remaining < 300 && !result }">
          <strong>{{ paper.title }}</strong>
          <span class="muted small">已答 {{ answeredCount }} / {{ paper.question_count }}</span>
          <span class="spacer" />
          <span v-if="!result" class="timer">剩余 {{ countdown }}</span>
          <button v-if="!result" class="btn btn-primary" type="button" :disabled="submitting" @click="submit()">
            {{ submitting ? '交卷判分中…' : '交卷' }}
          </button>
        </div>

        <section v-if="confirmOpen && !result" class="card card-pad confirm-panel">
          <p class="confirm-text">
            还有 {{ unansweredCount }} 题未作答，未作答的客观题按答错计分。确定交卷吗？
          </p>
          <div class="row gap-8">
            <button class="btn btn-primary" type="button" :disabled="submitting" @click="submit(true)">
              确认交卷
            </button>
            <button class="btn btn-ghost" type="button" @click="confirmOpen = false">继续作答</button>
          </div>
        </section>

        <section v-if="result" class="card card-pad score-card">
          <div class="score-main">
            <span class="score-value">{{ result.score }}</span>
            <span class="score-total">/ {{ result.total_score }} 分（客观题）</span>
          </div>
          <p class="muted small">
            用时 {{ Math.round(result.duration / 60) }} 分钟 · 客观题答对 {{ result.correct_count }} /
            {{ result.objective_count }} · 解答题 {{ result.subjective_count }} 道请对照答案自评 ·
            新增/更新错题 {{ result.wrong_collected }} 道
          </p>
          <div class="row gap-8">
            <RouterLink class="btn" to="/exams">查看成绩记录</RouterLink>
            <RouterLink
              class="btn"
              :to="`/papers/real?year=${year}&paper=${encodeURIComponent(paperName)}&version=analysis`"
            >
              整卷解析版
            </RouterLink>
          </div>
        </section>

        <article
          v-for="{ question, number } in flatQuestions"
          :key="question.id"
          class="card card-pad exam-question"
        >
          <div class="q-head">
            <span class="q-number">{{ number }}</span>
            <span class="chip">{{ question.type_label }}</span>
            <span v-if="result && resultMap.get(question.id)?.score" class="chip">
              得 {{ resultMap.get(question.id)?.earned }} / {{ resultMap.get(question.id)?.score }} 分
            </span>
            <span
              v-if="result && resultMap.get(question.id)?.is_correct === false"
              class="chip chip-wrong"
            >
              答错
            </span>
          </div>

          <p class="stem"><MathText :text="displayStem(question)" /></p>

          <div v-if="question.figure_urls?.length" class="figures">
            <img v-for="url in question.figure_urls" :key="url" :src="url" class="figure" alt="题目配图" />
          </div>

          <ul v-if="question.options?.length" class="options">
            <li
              v-for="option in question.options"
              :key="option.key"
              class="option"
              :class="{
                selectable: !result,
                selected: (answers[question.id] ?? '').includes(option.key),
                correct: result && (resultMap.get(question.id)?.standard_answer ?? '').includes(option.key),
                wrong:
                  result &&
                  (answers[question.id] ?? '').includes(option.key) &&
                  !(resultMap.get(question.id)?.standard_answer ?? '').includes(option.key),
              }"
              @click="choose(question, option.key)"
            >
              <span class="option-key">{{ option.key }}</span>
              <span><MathText :text="option.text" /></span>
            </li>
          </ul>

          <div v-else-if="question.question_type === 3" class="fill-row">
            <input
              v-model="answers[question.id]"
              class="input"
              type="text"
              placeholder="填写答案"
              :disabled="Boolean(result)"
            />
          </div>

          <div v-if="result" class="review">
            <p class="small">
              <strong>你的答案：</strong>{{ answers[question.id] || '（未作答）' }}
              <span class="sep">｜</span>
              <strong>参考答案：</strong><MathText :text="resultMap.get(question.id)?.standard_answer ?? ''" />
            </p>
            <RouterLink class="small detail-link" :to="`/questions/${question.id}`">查看完整解析 →</RouterLink>
          </div>
        </article>

        <div v-if="!result" class="bottom-submit">
          <button class="btn btn-primary" type="button" :disabled="submitting" @click="submit()">交卷并判分</button>
        </div>
      </template>
    </template>
  </div>
</template>

<style scoped>
.breadcrumb {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--c-muted);
  margin-bottom: 16px;
}

.sep {
  color: var(--c-line-strong);
}

.intro {
  max-width: 720px;
  margin: 30px auto;
}

.intro-title {
  font-size: 24px;
  margin-bottom: 12px;
}

.intro-options {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 20px;
}

.minutes-select {
  width: 220px;
}

.exam-bar {
  position: sticky;
  top: 76px;
  z-index: 10;
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 12px 18px;
  margin-bottom: 16px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: rgba(255, 255, 255, 0.95);
  backdrop-filter: blur(8px);
}

.exam-bar.urgent .timer {
  color: #c0392b;
}

.timer {
  font-family: var(--font-mono);
  font-size: 16px;
  color: var(--c-primary);
}

.score-card {
  margin-bottom: 16px;
  background: linear-gradient(150deg, #f3f8fd 0%, #ffffff 70%);
}

.confirm-panel {
  margin-bottom: 16px;
  border-color: #f0d9d5;
  background: #fdf7f5;
}

.confirm-text {
  margin-bottom: 10px;
  color: #8a4a3a;
}

.score-main {
  display: flex;
  align-items: baseline;
  gap: 10px;
  margin-bottom: 8px;
}

.score-value {
  font-family: var(--font-serif);
  font-size: 44px;
  color: var(--c-primary);
}

.score-total {
  color: var(--c-muted);
}

.exam-question {
  margin-bottom: 14px;
}

.q-head {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.q-number {
  font-family: var(--font-serif);
  font-size: 20px;
  color: var(--c-primary);
}

.chip-wrong {
  background: #fdeeea;
  color: #b23c26;
}

.stem {
  font-size: 16px;
  line-height: 2;
}

.figures {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: center;
  margin: 12px 0;
}

.figure {
  max-width: 100%;
  max-height: 320px;
  border: 1px solid var(--c-line);
  border-radius: 8px;
  padding: 8px;
  background: #fff;
}

.options {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
  margin-top: 12px;
}

.option {
  display: flex;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fcfdfe;
}

.option.selectable {
  cursor: pointer;
}

.option.selected {
  border-color: var(--c-primary);
  background: var(--c-primary-soft);
}

.option.correct {
  border-color: #7fb98a;
  background: #f0f9f1;
}

.option.wrong {
  border-color: #e0a49a;
  background: #fdf3f1;
}

.option-key {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--c-primary);
  font-weight: 600;
}

.fill-row {
  margin-top: 12px;
  max-width: 420px;
}

.review {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--c-line);
}

.detail-link {
  display: inline-block;
  margin-top: 6px;
  color: var(--c-primary);
}

.bottom-submit {
  display: flex;
  justify-content: center;
  padding: 10px 0 30px;
}
</style>
