<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { api } from '../api'
import type { AnswerResult, QuestionBrief, RecommendBasis, RecommendItem } from '../api/types'
import MathText from '../components/MathText.vue'
import { difficultyLabel } from '../constants'

const loading = ref(true)
const error = ref('')
const items = ref<RecommendItem[]>([])
const basis = ref<RecommendBasis | null>(null)

// 自适应练习：一次一题，提交后取下一题，连续 5 题给小结
const SESSION_SIZE = 5

interface StepRecord {
  code: string
  difficulty: number
  correct: boolean | null
}

const active = ref(false)
const finished = ref(false)
const sessionKpId = ref<number | null>(null)
const sessionKpName = ref('')
const history = ref<StepRecord[]>([])
const seenIds = ref<number[]>([])
const current = ref<QuestionBrief | null>(null)
const currentReason = ref('')
const currentDifficulty = ref(2)
const selected = ref<string[]>([])
const fillInput = ref('')
const solveInput = ref('')
const submitting = ref(false)
const answer = ref<AnswerResult | null>(null)
const standardAnswer = ref('')
const answerKeys = ref<Set<string>>(new Set())
const nextQuestion = ref<QuestionBrief | null>(null)
const nextReason = ref('')
const nextDifficulty = ref(2)
const sessionMessage = ref('')
const notice = ref('')
let startedAt = Date.now()

const isChoice = computed(() => [1, 2].includes(current.value?.question_type ?? 0))
const isMultiple = computed(() => current.value?.question_type === 2)
const isFill = computed(() => current.value?.question_type === 3)

const correctCount = computed(() => history.value.filter((item) => item.correct === true).length)
// 难度轨迹形如 3→4→3
const trajectory = computed(() => history.value.map((item) => item.difficulty).join('→') || '—')
const accuracyText = computed(() => {
  const rate = basis.value?.accuracy
  return rate === null || rate === undefined ? '暂无作答' : `${Math.round(rate * 100)}%`
})

const feedbackText = computed(() => {
  const result = answer.value
  if (!result) return ''
  if (result.is_correct === true) return '回答正确！下一题难度会提高一级'
  if (result.is_correct === false) {
    return result.auto_collected ? '回答错误，已自动收录到错题本，下一题难度降一级' : '回答错误，下一题难度降一级'
  }
  return '已记录本次作答'
})

const feedbackClass = computed(() => {
  if (answer.value?.is_correct === true) return 'correct'
  if (answer.value?.is_correct === false) return 'wrong'
  return ''
})

function rateText(rate: number | null): string {
  return rate === null ? '未测' : `${Math.round(rate * 100)}%`
}

async function loadDaily() {
  loading.value = true
  error.value = ''
  try {
    const data = await api.getDailyRecommend(10)
    items.value = data.items
    basis.value = data.basis
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

function resetAnswerState() {
  selected.value = []
  fillInput.value = ''
  solveInput.value = ''
  answer.value = null
  standardAnswer.value = ''
  answerKeys.value = new Set()
  notice.value = ''
  startedAt = Date.now()
}

function present(question: QuestionBrief, reason: string, difficulty: number) {
  current.value = question
  currentReason.value = reason
  currentDifficulty.value = difficulty
  seenIds.value = [...seenIds.value, question.id]
  history.value = [...history.value, { code: question.code, difficulty, correct: null }]
  resetAnswerState()
  nextQuestion.value = null
  nextReason.value = ''
  sessionMessage.value = ''
}

async function startSession(kpId: number | null, kpName: string) {
  active.value = true
  finished.value = false
  current.value = null
  history.value = []
  seenIds.value = []
  sessionKpId.value = kpId
  sessionKpName.value = kpName
  sessionMessage.value = ''
  nextQuestion.value = null
  resetAnswerState()
  submitting.value = true
  try {
    const result = await api.getAdaptiveNext({
      kp_id: kpId,
      difficulty: basis.value?.target_difficulty ?? 2,
      exclude_ids: [],
      last_correct: null,
    })
    if (result.question) {
      present(result.question, result.reason, result.difficulty)
    } else {
      sessionMessage.value = result.message ?? '该考点暂无更多未做题目'
      finished.value = true
    }
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    submitting.value = false
  }
}

function restart() {
  startSession(sessionKpId.value, sessionKpName.value)
}

function toggleOption(key: string) {
  if (answer.value || !isChoice.value) return
  if (isMultiple.value) {
    selected.value = selected.value.includes(key)
      ? selected.value.filter((item) => item !== key)
      : [...selected.value, key]
  } else {
    selected.value = [key]
  }
}

// 语义：selfAssessment 为空时由后端判分，解答题则传学生的对错自评
async function submit(selfAssessment?: boolean) {
  const question = current.value
  if (!question || submitting.value || answer.value) return
  const given = isChoice.value ? selected.value.join('') : isFill.value ? fillInput.value.trim() : solveInput.value.trim()
  if (selfAssessment === undefined && !given) return
  submitting.value = true
  try {
    answer.value = await api.submitAnswer({
      question_id: question.id,
      answer: given || null,
      is_correct: selfAssessment ?? null,
      duration: Math.max(1, Math.round((Date.now() - startedAt) / 1000)),
      mode: 'practice',
    })
    // 题目摘要不含答案，作答后取一次题目详情用于对照标准答案
    const detail = await api.getQuestion(question.id)
    standardAnswer.value = detail.answer
    answerKeys.value = new Set(detail.answer.match(/[A-E]/g) ?? [])
    const last = history.value[history.value.length - 1]
    if (last) last.correct = answer.value.is_correct

    if (history.value.length >= SESSION_SIZE) {
      finished.value = true
      return
    }
    const next = await api.getAdaptiveNext({
      kp_id: sessionKpId.value,
      difficulty: currentDifficulty.value,
      exclude_ids: seenIds.value,
      last_correct: answer.value.is_correct,
    })
    if (next.question) {
      nextQuestion.value = next.question
      nextReason.value = next.reason
      nextDifficulty.value = next.difficulty
    } else {
      sessionMessage.value = next.message ?? '该考点暂无更多未做题目'
      finished.value = true
    }
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    submitting.value = false
  }
}

function applyNext() {
  const question = nextQuestion.value
  if (!question) return
  present(question, nextReason.value, nextDifficulty.value)
}

onMounted(loadDaily)
</script>

<template>
  <div class="container page">
    <div class="page-head">
      <div>
        <h1 class="page-title">智能推荐</h1>
        <p class="page-subtitle">
          按薄弱考点与近期正确率排题，练习中难度随对错自动升降（纯规则引擎，不调用外部模型）
        </p>
      </div>
      <div class="row gap-8">
        <RouterLink class="btn" to="/plan/weak-points">薄弱点清单</RouterLink>
        <button class="btn" type="button" :disabled="loading" @click="loadDaily">刷新推荐</button>
      </div>
    </div>

    <p v-if="error" class="empty">加载失败：{{ error }}</p>
    <p v-else-if="loading" class="loading">正在生成今日推荐…</p>

    <template v-else>
      <section class="card card-pad basis-bar">
        <div class="basis-grid">
          <div class="basis-item">
            <span class="basis-label">目标难度</span>
            <strong class="basis-value">
              难度 {{ basis?.target_difficulty }} · {{ difficultyLabel(basis?.target_difficulty) }}
            </strong>
          </div>
          <div class="basis-item">
            <span class="basis-label">近期正确率</span>
            <strong class="basis-value">{{ accuracyText }}</strong>
          </div>
          <div class="basis-item">
            <span class="basis-label">近 30 题作答</span>
            <strong class="basis-value">{{ basis?.answered_recent ?? 0 }} 题</strong>
          </div>
          <div class="basis-item basis-weak">
            <span class="basis-label">薄弱考点</span>
            <div class="row wrap gap-6">
              <span v-for="kp in basis?.weak_kps ?? []" :key="kp.id" class="chip chip-red">
                {{ kp.name }} · {{ rateText(kp.rate) }}
              </span>
              <span v-if="!basis?.weak_kps.length" class="muted small">
                暂无薄弱考点，先按目标难度推荐
              </span>
            </div>
          </div>
        </div>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">今日推荐</h2>
          <span class="muted small">共 {{ items.length }} 题 · 未做过的优先，难度贴近目标</span>
        </div>

        <div v-if="items.length" class="recommend-list">
          <article v-for="(item, index) in items" :key="item.question.id" class="rec-card card">
            <div class="rec-head">
              <span class="rec-index">{{ index + 1 }}</span>
              <span class="q-code">{{ item.question.code }}</span>
              <span class="chip">{{ item.question.type_label }}</span>
              <span class="chip">{{ item.question.difficulty_label }}</span>
              <span class="spacer" />
              <RouterLink class="detail-link" :to="`/questions/${item.question.id}`">查看解析 →</RouterLink>
            </div>
            <p class="rec-stem"><MathText :text="item.question.stem" /></p>
            <div class="rec-foot">
              <span class="rec-reason">推荐理由：{{ item.reason }}</span>
              <span v-if="item.kp_name" class="chip chip-primary">{{ item.kp_name }}</span>
              <span class="spacer" />
              <button
                class="btn btn-primary btn-sm"
                type="button"
                @click="startSession(item.question.primary_kp?.id ?? null, item.kp_name ?? '全部考点')"
              >
                开始自适应练习
              </button>
            </div>
          </article>
        </div>
        <p v-else class="empty">暂无可推荐题目，先去题库做几道题再来。</p>
      </section>

      <section v-if="active" class="section">
        <div class="section-head">
          <h2 class="section-title">自适应练习</h2>
          <span class="muted small">
            {{ sessionKpName }} · 第 {{ Math.min(history.length, SESSION_SIZE) }}/{{ SESSION_SIZE }} 题 ·
            难度轨迹 {{ trajectory }}
          </span>
        </div>

        <article v-if="current" class="card card-pad practice-card">
          <div class="row wrap gap-8">
            <span class="q-code">{{ current.code }}</span>
            <span class="chip">{{ current.type_label }}</span>
            <span class="chip chip-accent">难度 {{ currentDifficulty }} · {{ difficultyLabel(currentDifficulty) }}</span>
            <span class="spacer" />
            <span class="muted small">{{ currentReason }}</span>
          </div>

          <p class="practice-stem"><MathText :text="current.stem" /></p>

          <div v-if="current.options?.length" class="option-grid">
            <button
              v-for="option in current.options"
              :key="option.key"
              class="option-btn"
              type="button"
              :class="{
                selected: selected.includes(option.key),
                correct: !!answer && answerKeys.has(option.key),
                wrong: !!answer && selected.includes(option.key) && !answerKeys.has(option.key),
              }"
              :disabled="!!answer"
              @click="toggleOption(option.key)"
            >
              <span class="option-key">{{ option.key }}</span>
              <span class="option-text"><MathText :text="option.text" /></span>
            </button>
          </div>

          <div v-if="!answer" class="answer-panel">
            <template v-if="isChoice">
              <span class="muted small">{{ isMultiple ? '多选题：点击选项作答，可多选' : '单选题：点击选项作答' }}</span>
              <button
                class="btn btn-primary"
                type="button"
                :disabled="!selected.length || submitting"
                @click="submit()"
              >
                {{ submitting ? '判分中…' : '提交答案' }}
              </button>
            </template>
            <template v-else-if="isFill">
              <input
                v-model="fillInput"
                class="input fill-input"
                type="text"
                placeholder="填写答案，支持 LaTeX，如 \frac{1}{2}"
                @keyup.enter="submit()"
              />
              <button
                class="btn btn-primary"
                type="button"
                :disabled="!fillInput.trim() || submitting"
                @click="submit()"
              >
                {{ submitting ? '判分中…' : '提交答案' }}
              </button>
            </template>
            <template v-else>
              <textarea
                v-model="solveInput"
                class="solve-input"
                rows="3"
                placeholder="写下解答过程（可选，支持 LaTeX），提交后显示标准答案"
              />
              <div class="row wrap gap-8 solve-actions">
                <span class="muted small">解答题不自动判分，对照标准答案后自评：</span>
                <button class="btn" type="button" :disabled="submitting" @click="submit(true)">我答对了</button>
                <button class="btn" type="button" :disabled="submitting" @click="submit(false)">我答错了</button>
              </div>
            </template>
          </div>

          <div v-else class="feedback">
            <div class="result-banner" :class="feedbackClass">{{ feedbackText }}</div>
            <div class="answer-line">
              <span class="muted small">标准答案</span>
              <span class="answer-text"><MathText :text="standardAnswer" /></span>
            </div>
            <div class="row wrap gap-8">
              <button v-if="nextQuestion" class="btn btn-primary" type="button" @click="applyNext">
                下一题 →
              </button>
              <span v-if="sessionMessage" class="muted small">{{ sessionMessage }}</span>
            </div>
          </div>
          <p v-if="notice" class="notice small">{{ notice }}</p>
        </article>
        <p v-else-if="sessionMessage" class="empty">{{ sessionMessage }}</p>

        <section v-if="finished" class="card card-pad summary-card">
          <h3 class="summary-title">本组练习小结</h3>
          <div class="summary-grid">
            <div class="summary-item">
              <span class="muted small">完成题量</span>
              <strong>{{ history.filter((item) => item.correct !== null).length }} 题</strong>
            </div>
            <div class="summary-item">
              <span class="muted small">答对</span>
              <strong>{{ correctCount }} 题</strong>
            </div>
            <div class="summary-item">
              <span class="muted small">难度轨迹</span>
              <strong>{{ trajectory }}</strong>
            </div>
          </div>
          <div class="row wrap gap-8">
            <button class="btn btn-primary" type="button" @click="restart">重新开始</button>
            <button class="btn" type="button" @click="loadDaily">刷新推荐</button>
          </div>
        </section>
      </section>
    </template>
  </div>
</template>

<style scoped>
.basis-bar {
  background: linear-gradient(150deg, #f6fafd 0%, #ffffff 70%);
  border-color: #dde7f1;
}

.basis-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 16px;
  align-items: start;
}

.basis-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.basis-label {
  font-size: 12px;
  letter-spacing: 0.06em;
  color: var(--c-muted);
}

.basis-value {
  font-family: var(--font-serif);
  font-size: 17px;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.basis-weak {
  grid-column: span 1;
}

.recommend-list {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.rec-card {
  padding: 16px 20px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  transition: border-color 0.18s ease, box-shadow 0.18s ease;
}

.rec-card:hover {
  border-color: #c8d6e5;
  box-shadow: var(--shadow-md);
}

.rec-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.rec-index {
  display: grid;
  place-items: center;
  width: 22px;
  height: 22px;
  border-radius: 6px;
  background: var(--c-primary-soft);
  color: var(--c-primary);
  font-size: 12px;
  font-family: var(--font-mono);
}

.q-code {
  font-family: var(--font-mono);
  font-size: 12px;
  color: var(--c-muted);
}

.detail-link {
  font-size: 13px;
  color: var(--c-primary);
  white-space: nowrap;
}

.detail-link:hover {
  text-decoration: underline;
}

.rec-stem {
  font-size: 15px;
  line-height: 1.85;
  color: var(--c-ink);
  display: -webkit-box;
  -webkit-line-clamp: 3;
  line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.rec-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 10px;
  border-top: 1px dashed var(--c-line);
}

.rec-reason {
  font-size: 13px;
  color: var(--c-accent);
}

.practice-card {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.practice-stem {
  font-size: 17px;
  line-height: 2;
}

.option-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 10px;
}

.option-btn {
  display: flex;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fcfdfe;
  text-align: left;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.option-btn:hover:not([disabled]) {
  border-color: var(--c-primary);
}

.option-btn.selected {
  border-color: var(--c-primary);
  background: var(--c-primary-soft);
}

.option-btn.correct {
  border-color: #7fb98a;
  background: #f0f9f1;
}

.option-btn.wrong {
  border-color: #e0a49a;
  background: #fdf3f1;
}

.option-key {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--c-primary);
  font-weight: 600;
  line-height: 1.9;
}

.option-text {
  flex: 1;
}

.answer-panel {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.fill-input {
  flex: 1;
  min-width: 240px;
}

.solve-input {
  width: 100%;
  flex-basis: 100%;
  border: 1px solid var(--c-line);
  border-radius: 8px;
  padding: 10px 12px;
  font: inherit;
  line-height: 1.7;
  resize: vertical;
}

.solve-actions {
  width: 100%;
}

.feedback {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.result-banner {
  padding: 10px 16px;
  border-radius: var(--radius-md);
  font-size: 14px;
  background: var(--c-primary-soft);
  color: var(--c-ink-soft);
}

.result-banner.correct {
  background: var(--c-green-soft);
  color: var(--c-green);
}

.result-banner.wrong {
  background: var(--c-red-soft);
  color: var(--c-red);
}

.answer-line {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.answer-text {
  font-size: 16px;
  font-weight: 600;
  color: var(--c-green);
}

.summary-card {
  margin-top: 16px;
  border-color: #d8eadf;
  background: linear-gradient(150deg, #f7fbf8 0%, #ffffff 60%);
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.summary-title {
  font-size: 16px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 12px;
}

.summary-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.summary-item strong {
  font-family: var(--font-serif);
  font-size: 20px;
  color: var(--c-primary);
  font-variant-numeric: tabular-nums;
}

.notice {
  color: var(--c-red);
}
</style>
