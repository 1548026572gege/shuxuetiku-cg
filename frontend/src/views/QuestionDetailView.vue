<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { api } from '../api'
import type {
  AiGradeResult,
  AiVariantItem,
  AnswerResult,
  AuditItem,
  MyGradeItem,
  QuestionDetail,
  QuestionVersionItem,
} from '../api/types'
import MathText from '../components/MathText.vue'
import { useAuthStore } from '../stores/auth'

// 几何画板依赖较重（JSXGraph 约 260 KB gzip、three 约 190 KB gzip），按需加载
const GeometryBoard = defineAsyncComponent(() => import('../components/GeometryBoard.vue'))
const Geometry3DBoard = defineAsyncComponent(() => import('../components/Geometry3DBoard.vue'))

const route = useRoute()
const auth = useAuthStore()

const question = ref<QuestionDetail | null>(null)
const loading = ref(true)
const error = ref('')
const revealed = ref(false)
const favoriteBusy = ref(false)
const wrongBusy = ref(false)
const notice = ref('')

// 在线作答：选择题点选、填空题输入、主观题自评
const selected = ref<string[]>([])
const fillAnswer = ref('')
const submitting = ref(false)
const result = ref<AnswerResult | null>(null)
let startedAt = Date.now()

const isChoice = computed(() => [1, 2].includes(question.value?.question_type ?? 0))
const isMultiple = computed(() => question.value?.question_type === 2)
const isFill = computed(() => question.value?.question_type === 3)
// 解答题（解答/证明/应用题）才提供 AI 分步解析
const isSolveQuestion = computed(() => [4, 5, 6].includes(question.value?.question_type ?? 0))
const reviewMode = computed(() => route.query.mode === 'review')
const correctKeys = computed(() => new Set(question.value?.answer?.match(/[A-E]/g) ?? []))

const resultText = computed(() => {
  const current = result.value
  if (!current) return ''
  if (reviewMode.value && current.review_stage !== null && current.review_stage !== undefined) {
    if (current.is_correct === false) return '回答错误，复习进度已重置，1 天后再复习'
    if (current.is_correct === true) {
      if (current.review_stage >= 4) return '回答正确！四个复习阶段全部完成，标记为已掌握'
      const next = current.next_review_at ? `，下次复习 ${current.next_review_at.slice(0, 10)}` : ''
      return `回答正确！复习进度 ${current.review_stage}/4${next}`
    }
  }
  if (current.is_correct === true) return '回答正确！'
  if (current.is_correct === false) {
    return current.auto_collected ? '回答错误，已自动收录到错题本' : '回答错误'
  }
  if (current.answer && current.answer.trim()) return '已提交，等待教师批改'
  return '已记录本次作答'
})

const sourceUrl = computed(() => question.value?.source?.match(/https?:\/\/\S+/)?.[0] ?? '')
const sourceText = computed(() =>
  (question.value?.source ?? '').replace(/https?:\/\/\S+/g, '').replace(/\s*·\s*$/, ''),
)
// 有配图时去掉题干末尾的“（配图见原卷）”
const displayStem = computed(() => {
  const stem = question.value?.stem ?? ''
  return question.value?.figure_urls?.length
    ? stem.replace(/\s*（配图见原卷）\s*$/, '')
    : stem
})

const originChipClass = (origin: string) => {
  if (origin === '真题') return 'chip-primary'
  if (origin === '母题') return 'chip-accent'
  if (origin === '变式') return 'chip-green'
  return ''
}

async function load(id: number) {
  loading.value = true
  error.value = ''
  revealed.value = false
  notice.value = ''
  selected.value = []
  fillAnswer.value = ''
  solveAnswer.value = ''
  answerImages.value = []
  imageError.value = ''
  aiResult.value = null
  aiError.value = ''
  aiAnalysis.value = ''
  aiAnalysisError.value = ''
  variants.value = []
  variantError.value = ''
  result.value = null
  myGrade.value = null
  startedAt = Date.now()
  try {
    question.value = await api.getQuestion(id)
    await Promise.all([loadHistory(id), loadMyGrade(id)])
  } catch (err) {
    error.value = (err as Error).message
  } finally {
    loading.value = false
  }
}

// 教师人工批改结果：登录后查当前用户在该题上最近一条已批改记录
const myGrade = ref<MyGradeItem | null>(null)

async function loadMyGrade(id: number) {
  myGrade.value = null
  if (!auth.token) return
  try {
    myGrade.value = await api.getMyGrade(id)
  } catch {
    myGrade.value = null
  }
}

function formatGradeTime(value: string): string {
  return value.replace('T', ' ').slice(0, 16)
}

// 内容版本与审核
const versions = ref<QuestionVersionItem[]>([])
const audits = ref<AuditItem[]>([])
const versionBusy = ref(false)
const auditFormOpen = ref(false)
const auditOutput = ref('')
const auditBusy = ref(false)

async function loadHistory(id: number) {
  try {
    const [versionList, auditList] = await Promise.all([
      api.getQuestionVersions(id),
      api.getQuestionAudits(id),
    ])
    versions.value = versionList
    audits.value = auditList
  } catch {
    versions.value = []
    audits.value = []
  }
}

function requireLogin(): boolean {
  if (!auth.token) {
    notice.value = '请先登录后再保存版本或提交审核'
    return false
  }
  return true
}

async function saveVersion() {
  const current = question.value
  if (!current || !requireLogin()) return
  const note = window.prompt('版本说明（可留空）', '手动保存')
  if (note === null) return
  versionBusy.value = true
  try {
    await api.saveQuestionVersion(current.id, note || '手动保存')
    await loadHistory(current.id)
    notice.value = '已保存当前内容为新版本'
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    versionBusy.value = false
  }
}

async function submitAudit() {
  const current = question.value
  if (!current || !requireLogin()) return
  if (!auditOutput.value.trim()) {
    notice.value = '请先填写待审内容'
    return
  }
  auditBusy.value = true
  try {
    await api.submitAudit(current.id, { output: auditOutput.value.trim(), source: 'manual' })
    auditOutput.value = ''
    auditFormOpen.value = false
    await loadHistory(current.id)
    notice.value = '已提交，等待审核'
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    auditBusy.value = false
  }
}

async function reviewAudit(item: AuditItem, approve: boolean) {
  const current = question.value
  if (!current || !requireLogin()) return
  const note = window.prompt(approve ? '审核意见（写入解析时留空即用默认说明）' : '驳回原因', '')
  if (note === null) return
  auditBusy.value = true
  try {
    await api.reviewAudit(item.id, {
      approve,
      note: note || null,
      apply: approve,
      target: 'analysis',
    })
    await loadHistory(current.id)
    if (approve) question.value = await api.getQuestion(current.id)
    notice.value = approve ? '已通过并写入解析，已生成版本' : '已驳回'
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    auditBusy.value = false
  }
}

async function restoreTo(version: QuestionVersionItem) {
  const current = question.value
  if (!current || !requireLogin()) return
  if (!window.confirm(`确定回滚到 v${version.version_no}？当前内容会先自动备份。`)) return
  versionBusy.value = true
  try {
    await api.restoreQuestionVersion(version.id)
    question.value = await api.getQuestion(current.id)
    await loadHistory(current.id)
    notice.value = `已回滚到 v${version.version_no}`
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    versionBusy.value = false
  }
}

// 解答题：作答文本 + 作答图片 + AI 批改
const solveAnswer = ref('')
const aiBusy = ref(false)
const aiResult = ref<AiGradeResult | null>(null)
const aiError = ref('')

// 作答图片：前端压缩成 JPEG dataURL 后上传换 URL，随作答一起提交（最多 3 张）
const MAX_ANSWER_IMAGES = 3
const MAX_IMAGE_EDGE = 1600
const IMAGE_QUALITY = 0.8
const answerImages = ref<string[]>([])
const imageBusy = ref(false)
const imageError = ref('')
const imageInput = ref<HTMLInputElement | null>(null)

function pickImage() {
  if (!auth.isLoggedIn) {
    notice.value = '请先登录后再上传作答图片'
    return
  }
  imageInput.value?.click()
}

// 用 canvas 把图片压成长边 ≤1600px、质量 0.8 的 JPEG dataURL
function compressImage(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('读取图片失败'))
    reader.onload = () => {
      const image = new Image()
      image.onerror = () => reject(new Error('图片解码失败，请换一张'))
      image.onload = () => {
        const scale = Math.min(1, MAX_IMAGE_EDGE / Math.max(image.width, image.height))
        const canvas = document.createElement('canvas')
        canvas.width = Math.max(1, Math.round(image.width * scale))
        canvas.height = Math.max(1, Math.round(image.height * scale))
        const context = canvas.getContext('2d')
        if (context === null) {
          reject(new Error('当前浏览器不支持图片压缩'))
          return
        }
        context.drawImage(image, 0, 0, canvas.width, canvas.height)
        resolve(canvas.toDataURL('image/jpeg', IMAGE_QUALITY))
      }
      image.src = String(reader.result)
    }
    reader.readAsDataURL(file)
  })
}

async function onImagePicked(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  // 清空后同一张图也能再次选择
  input.value = ''
  if (!files.length) return
  const remain = MAX_ANSWER_IMAGES - answerImages.value.length
  if (remain <= 0) {
    imageError.value = `最多上传 ${MAX_ANSWER_IMAGES} 张作答图片`
    return
  }
  imageError.value = ''
  imageBusy.value = true
  try {
    for (const file of files.slice(0, remain)) {
      const dataUrl = await compressImage(file)
      const uploaded = await api.uploadAnswerImage(dataUrl)
      answerImages.value = [...answerImages.value, uploaded.url]
    }
    if (files.length > remain) {
      imageError.value = `最多 ${MAX_ANSWER_IMAGES} 张，已忽略多余的 ${files.length - remain} 张`
    }
  } catch (err) {
    imageError.value = (err as Error).message
  } finally {
    imageBusy.value = false
  }
}

function removeAnswerImage(url: string) {
  answerImages.value = answerImages.value.filter((item) => item !== url)
}

function openImage(url: string) {
  window.open(url, '_blank', 'noopener')
}

async function runAiGrade() {
  const current = question.value
  if (!current || aiBusy.value) return
  if (!auth.isLoggedIn) {
    notice.value = '请先登录后再使用 AI 批改'
    return
  }
  aiBusy.value = true
  aiError.value = ''
  aiResult.value = null
  try {
    aiResult.value = await api.aiGrade({
      question_id: current.id,
      answer: solveAnswer.value.trim() || '学生未填写',
      max_score: current.score,
    })
    // 批改结果写入内容审核队列，刷新记录
    await loadHistory(current.id)
  } catch (err) {
    aiError.value = (err as Error).message
  } finally {
    aiBusy.value = false
  }
}

// AI 分步解析与变式题：结果都先进内容审核队列，教师通过后才入库
const aiAnalysis = ref('')
const aiAnalysisBusy = ref(false)
const aiAnalysisError = ref('')
const variants = ref<AiVariantItem[]>([])
const variantBusy = ref(false)
const variantError = ref('')

async function runAiAnalysis() {
  const current = question.value
  if (!current || aiAnalysisBusy.value) return
  if (!auth.isLoggedIn) {
    notice.value = '请先登录后再使用 AI 分步解析'
    return
  }
  aiAnalysisBusy.value = true
  aiAnalysisError.value = ''
  aiAnalysis.value = ''
  try {
    const result = await api.aiSolve(current.id)
    aiAnalysis.value = result.analysis
    notice.value = 'AI 解析已生成，已提交审核队列'
    await loadHistory(current.id)
  } catch (err) {
    aiAnalysisError.value = (err as Error).message
  } finally {
    aiAnalysisBusy.value = false
  }
}

async function generateVariant() {
  const current = question.value
  if (!current || variantBusy.value) return
  if (!auth.isLoggedIn) {
    notice.value = '请先登录后再生成变式题'
    return
  }
  variantBusy.value = true
  variantError.value = ''
  try {
    const result = await api.aiVariant(current.id, 1)
    variants.value = [...variants.value, ...result.items]
    notice.value = '变式题已生成，已提交审核队列'
    await loadHistory(current.id)
  } catch (err) {
    variantError.value = (err as Error).message
  } finally {
    variantBusy.value = false
  }
}

function toggleOption(key: string) {
  if (result.value || !isChoice.value) return
  if (isMultiple.value) {
    selected.value = selected.value.includes(key)
      ? selected.value.filter((item) => item !== key)
      : [...selected.value, key]
  } else {
    selected.value = [key]
  }
}

async function submitAnswer(selfAssessment?: boolean) {
  if (!question.value || submitting.value) return
  // 选择题、填空题、解答题统一取当前作答内容，解答题文字作答也会写入后端待教师批改
  const answer = isChoice.value
    ? selected.value.join('')
    : isFill.value
      ? fillAnswer.value.trim()
      : solveAnswer.value.trim()
  if (!answer && !answerImages.value.length) {
    notice.value = isSolveQuestion.value ? '请先写下解答过程或上传作答图片' : '请先填写答案'
    return
  }
  submitting.value = true
  try {
    result.value = await api.submitAnswer({
      question_id: question.value.id,
      answer: answer || null,
      // 解答题不再由学生自评直接给分：练习模式留空待批改，仅错题复习模式保留自评
      is_correct: isSolveQuestion.value && !reviewMode.value ? null : (selfAssessment ?? null),
      duration: Math.max(1, Math.round((Date.now() - startedAt) / 1000)),
      mode: reviewMode.value ? 'review' : 'practice',
      image_urls: answerImages.value,
    })
    revealed.value = true
    if (result.value.auto_collected) question.value.in_wrong_book = true
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    submitting.value = false
  }
}

async function toggleFavorite() {
  if (!question.value || favoriteBusy.value) return
  favoriteBusy.value = true
  try {
    if (question.value.is_favorite) {
      const favorites = await api.listFavorites({ page_size: 100 })
      const target = favorites.items.find((item) => item.question_id === question.value?.id)
      if (target) await api.removeFavorite(target.id)
      question.value.is_favorite = false
      notice.value = '已取消收藏'
    } else {
      await api.addFavorite(question.value.id)
      question.value.is_favorite = true
      notice.value = '已加入收藏'
    }
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    favoriteBusy.value = false
  }
}

async function addToWrongBook() {
  if (!question.value || wrongBusy.value || question.value.in_wrong_book) return
  wrongBusy.value = true
  try {
    await api.addWrongQuestion(question.value.id)
    question.value.in_wrong_book = true
    notice.value = '已加入错题本，可在错题本中标注错因并重做'
  } catch (err) {
    notice.value = (err as Error).message
  } finally {
    wrongBusy.value = false
  }
}

onMounted(() => load(Number(route.params.id)))

watch(
  () => route.params.id,
  (value) => {
    if (value) load(Number(value))
  },
)
</script>

<template>
  <div class="container page">
    <nav class="breadcrumb small">
      <RouterLink to="/questions">题库检索</RouterLink>
      <span class="sep">/</span>
      <span v-if="question">{{ question.code }}</span>
      <span v-else>题目详情</span>
    </nav>

    <p v-if="loading" class="loading">正在加载题目…</p>
    <p v-else-if="error" class="empty">加载失败：{{ error }}</p>

    <template v-else-if="question">
      <div class="detail-head">
        <div class="row wrap gap-8">
          <span class="chip" :class="originChipClass(question.origin)">{{ question.origin }}</span>
          <span class="chip">{{ question.type_label }}</span>
          <span class="chip">{{ question.difficulty_label }}</span>
          <span class="chip" v-if="question.stage">{{ question.stage }}</span>
          <span class="chip" v-if="question.score">{{ question.score }} 分</span>
          <span class="chip" v-if="question.duration">建议 {{ Math.round(question.duration / 60) }} 分钟</span>
          <span v-if="reviewMode" class="chip chip-accent">错题复习</span>
        </div>
        <span class="muted small">{{ question.source_label }}</span>
      </div>

      <article class="card card-pad stem-card">
        <p class="stem">
          <MathText :text="displayStem" />
        </p>

        <div v-if="question.figure_urls?.length" class="figures">
          <figure v-for="(url, index) in question.figure_urls" :key="url" class="figure">
            <img :src="url" :alt="`题目配图 ${index + 1}`" loading="lazy" />
          </figure>
        </div>

        <div v-if="question.geometry" class="geometry-block">
          <div class="geometry-caption muted small">可交互图形（JSXGraph，支持拖动与联动）</div>
          <GeometryBoard :spec="question.geometry" />
        </div>

        <div v-if="question.geometry3d" class="geometry-block">
          <div class="geometry-caption muted small">三维图形（可拖动旋转、滚轮缩放）</div>
          <Geometry3DBoard :spec="question.geometry3d" />
        </div>

        <ul v-if="question.options?.length" class="options">
          <li
            v-for="option in question.options"
            :key="option.key"
            class="option"
            :class="{
              selectable: isChoice && !result,
              selected: selected.includes(option.key),
              correct: result && correctKeys.has(option.key),
              wrong: result && selected.includes(option.key) && !correctKeys.has(option.key),
            }"
            @click="toggleOption(option.key)"
          >
            <span class="option-key">{{ option.key }}</span>
            <span class="option-text"><MathText :text="option.text" /></span>
          </li>
        </ul>

        <div v-if="!result" class="answer-panel">
          <template v-if="isChoice">
            <span class="muted small">{{ isMultiple ? '多选题：点击选项作答，可多选' : '单选题：点击选项作答' }}</span>
            <button
              class="btn btn-primary"
              type="button"
              :disabled="!selected.length || submitting"
              @click="submitAnswer()"
            >
              {{ submitting ? '判分中…' : '提交答案' }}
            </button>
          </template>
          <template v-else-if="isFill">
            <input
              v-model="fillAnswer"
              class="input fill-input"
              type="text"
              placeholder="填写答案，支持 LaTeX，如 \frac{1}{2}"
              @keyup.enter="submitAnswer()"
            />
            <button
              class="btn btn-primary"
              type="button"
              :disabled="!fillAnswer.trim() || submitting"
              @click="submitAnswer()"
            >
              {{ submitting ? '判分中…' : '提交答案' }}
            </button>
          </template>
          <template v-else>
            <textarea
              v-model="solveAnswer"
              class="solve-input"
              rows="4"
              placeholder="写下解答过程，支持 LaTeX，如 $x=\frac{1}{2}$；留空则按「学生未填写」批改"
            />
            <div v-if="isSolveQuestion" class="answer-images">
              <div class="row wrap gap-8">
                <button
                  class="btn btn-sm"
                  type="button"
                  :disabled="imageBusy || answerImages.length >= MAX_ANSWER_IMAGES"
                  @click="pickImage"
                >
                  {{ imageBusy ? '上传中…' : '上传作答图片' }}
                </button>
                <span class="muted small">
                  拍照或截图，最多 {{ MAX_ANSWER_IMAGES }} 张（自动压缩后上传，教师批改时可看图给分）
                </span>
              </div>
              <input
                ref="imageInput"
                class="image-input"
                type="file"
                accept="image/*"
                multiple
                @change="onImagePicked"
              />
              <ul v-if="answerImages.length" class="answer-image-list">
                <li v-for="(url, index) in answerImages" :key="url" class="answer-image-item">
                  <img
                    :src="url"
                    :alt="`作答图片 ${index + 1}`"
                    loading="lazy"
                    @click="openImage(url)"
                  />
                  <button class="image-remove" type="button" title="删除" @click="removeAnswerImage(url)">
                    ×
                  </button>
                </li>
              </ul>
              <p v-if="imageError" class="ai-error small">{{ imageError }}</p>
            </div>
            <div class="row wrap gap-8 solve-actions">
              <template v-if="reviewMode">
                <span class="muted small">错题复习：对照答案后自评</span>
                <button class="btn" type="button" :disabled="submitting" @click="submitAnswer(true)">我答对了</button>
                <button class="btn" type="button" :disabled="submitting" @click="submitAnswer(false)">我答错了</button>
              </template>
              <template v-else>
                <span class="muted small">主观题不自动判分，提交后进入教师待批改队列</span>
                <button
                  class="btn btn-primary"
                  type="button"
                  :disabled="submitting"
                  @click="submitAnswer()"
                >
                  {{ submitting ? '提交中…' : '提交作答（待批改）' }}
                </button>
              </template>
              <button class="btn" type="button" :disabled="aiBusy" @click="runAiGrade">
                {{ aiBusy ? 'AI 批改中…' : 'AI 批改' }}
              </button>
            </div>
          </template>
          <span v-if="!auth.isLoggedIn" class="muted small">
            <RouterLink to="/login">登录</RouterLink>后作答将自动判分并收录错题
          </span>
        </div>
        <div
          v-else
          class="result-banner"
          :class="{ correct: result.is_correct === true, wrong: result.is_correct === false }"
        >
          {{ resultText }}
        </div>

        <section v-if="aiResult || aiError" class="ai-panel card card-pad">
          <h2 class="block-title"><span class="block-index">AI</span>AI 批改结果</h2>
          <p v-if="aiError" class="ai-error small">
            {{ aiError }} · <RouterLink to="/settings/ai">去 AI 设置</RouterLink>
          </p>
          <template v-else-if="aiResult">
            <p class="ai-score">
              得分 <strong>{{ aiResult.score ?? '待人工判定' }}</strong>
              <span class="muted small">/ {{ aiResult.max_score }} 分</span>
            </p>
            <div v-if="aiResult.points.length" class="ai-block">
              <h3 class="mini-title">得分点</h3>
              <ul>
                <li v-for="point in aiResult.points" :key="point"><MathText :text="point" /></li>
              </ul>
            </div>
            <div v-if="aiResult.mistakes.length" class="ai-block">
              <h3 class="mini-title">失分原因</h3>
              <ul>
                <li v-for="mistake in aiResult.mistakes" :key="mistake"><MathText :text="mistake" /></li>
              </ul>
            </div>
            <div v-if="aiResult.suggestion" class="ai-block">
              <h3 class="mini-title">改进建议</h3>
              <p class="body-text"><MathText :text="aiResult.suggestion" /></p>
            </div>
            <div v-if="aiResult.analysis" class="ai-block">
              <h3 class="mini-title">分步点评</h3>
              <p class="body-text"><MathText :text="aiResult.analysis" /></p>
            </div>
            <p class="muted small">AI 批改仅供参考，结果已进入内容审核队列，教师复核后才入库。</p>
          </template>
        </section>

        <section v-if="variants.length || variantError" class="card card-pad ai-variant">
          <h2 class="block-title"><span class="block-index">变式</span>AI 生成的变式题（待教师审核）</h2>
          <p v-if="variantError" class="ai-error small">
            {{ variantError }} · <RouterLink to="/settings/ai">去 AI 设置</RouterLink>
          </p>
          <ul v-if="variants.length" class="variant-list">
            <li v-for="(item, index) in variants" :key="index" class="variant-item">
              <details open>
                <summary class="mini-title">
                  变式 {{ index + 1 }}（已提交审核队列）
                </summary>
                <p class="body-text"><MathText :text="item.stem" /></p>
                <ul v-if="item.options?.length" class="variant-options">
                  <li v-for="option in item.options" :key="option.key">
                    <span class="option-key">{{ option.key }}</span>
                    <MathText :text="option.text" />
                  </li>
                </ul>
                <p class="body-text"><strong>答案：</strong><MathText :text="item.answer" /></p>
                <p class="body-text"><strong>解析：</strong><MathText :text="item.analysis" /></p>
              </details>
            </li>
          </ul>
        </section>

        <div class="action-bar">
          <button class="btn btn-primary" type="button" @click="revealed = !revealed">
            {{ revealed ? '收起答案与解析' : '先思考，再看答案与解析' }}
          </button>
          <button class="btn" type="button" :disabled="variantBusy" @click="generateVariant">
            {{ variantBusy ? '生成中…' : '生成变式题' }}
          </button>
          <button class="btn" type="button" :disabled="favoriteBusy" @click="toggleFavorite">
            {{ question.is_favorite ? '★ 已收藏' : '☆ 收藏' }}
          </button>
          <button
            class="btn"
            type="button"
            :disabled="wrongBusy || question.in_wrong_book"
            @click="addToWrongBook"
          >
            {{ question.in_wrong_book ? '已在错题本' : '加入错题本' }}
          </button>
          <span class="spacer" />
          <span v-if="notice" class="notice small">{{ notice }}</span>
        </div>
      </article>

      <section v-if="myGrade" class="card card-pad teacher-grade">
        <div class="row wrap gap-8">
          <span class="chip chip-green">教师批改</span>
          <strong class="teacher-score">{{ myGrade.score }} / {{ myGrade.max_score }} 分</strong>
          <span class="spacer" />
          <span class="muted small">{{ myGrade.grader_name }}</span>
          <span class="muted small">{{ formatGradeTime(myGrade.reviewed_at) }}</span>
        </div>
        <p v-if="myGrade.comment" class="teacher-comment"><MathText :text="myGrade.comment" /></p>
        <p v-else class="muted small">教师未填写评语</p>
        <div v-if="myGrade.image_urls?.length" class="answer-images">
          <span class="muted small">本次作答上传的图片</span>
          <ul class="answer-image-list">
            <li v-for="(url, index) in myGrade.image_urls" :key="url" class="answer-image-item">
              <img :src="url" :alt="`作答图片 ${index + 1}`" loading="lazy" @click="openImage(url)" />
            </li>
          </ul>
        </div>
      </section>

      <transition name="fade">
        <div v-if="revealed" class="reveal">
          <section class="card card-pad answer-card">
            <h2 class="block-title"><span class="block-index">答案</span>标准答案</h2>
            <p class="answer-text"><MathText :text="question.answer" /></p>
          </section>

          <section v-if="question.analysis || isSolveQuestion" class="card card-pad">
            <div class="row wrap gap-8 section-row">
              <h2 class="block-title"><span class="block-index">解析</span>分步过程</h2>
              <button
                v-if="isSolveQuestion"
                class="btn btn-sm"
                type="button"
                :disabled="aiAnalysisBusy"
                @click="runAiAnalysis"
              >
                {{ aiAnalysisBusy ? 'AI 解析中…' : 'AI 分步解析' }}
              </button>
            </div>
            <p v-if="question.analysis" class="body-text"><MathText :text="question.analysis" /></p>
            <p v-else class="muted small">题库暂无解析，可用 AI 生成分步解析。</p>
            <p v-if="aiAnalysisError" class="ai-error small">
              {{ aiAnalysisError }} · <RouterLink to="/settings/ai">去 AI 设置</RouterLink>
            </p>
            <details v-if="aiAnalysis" class="ai-fold" open>
              <summary class="mini-title">AI 生成的解析（待教师审核）</summary>
              <p class="body-text"><MathText :text="aiAnalysis" /></p>
              <p class="muted small">已提交审核队列，教师通过后写入题目解析。</p>
            </details>
          </section>

          <section v-if="question.board_content" class="card card-pad board-card">
            <h2 class="block-title"><span class="block-index">板书</span>板书式解答</h2>
            <p class="board-text"><MathText :text="question.board_content" /></p>
          </section>

          <div class="two-col">
            <section v-if="question.tips" class="card card-pad">
              <h2 class="block-title"><span class="block-index">技巧</span>答题技巧</h2>
              <p class="body-text"><MathText :text="question.tips" /></p>
            </section>
            <section v-if="question.pitfalls" class="card card-pad pitfall-card">
              <h2 class="block-title"><span class="block-index">易错</span>易错提醒</h2>
              <p class="body-text"><MathText :text="question.pitfalls" /></p>
            </section>
          </div>

          <section v-if="question.summary" class="card card-pad summary-card">
            <h2 class="block-title"><span class="block-index">总结</span>方法总结与反思</h2>
            <p class="body-text"><MathText :text="question.summary" /></p>
          </section>
        </div>
      </transition>

      <section v-if="question.knowledge_points.length" class="section">
        <div class="section-head">
          <h2 class="section-title">关联考点</h2>
        </div>
        <div class="row wrap gap-8">
          <RouterLink
            v-for="kp in question.knowledge_points"
            :key="kp.id"
            class="chip chip-primary kp-link"
            :to="`/questions?kp_id=${kp.id}`"
          >
            {{ kp.name }}
          </RouterLink>
        </div>
      </section>

      <section v-if="question.relations.length" class="section">
        <div class="section-head">
          <h2 class="section-title">母题 · 变式 · 真题关联</h2>
        </div>
        <div class="relation-list">
          <RouterLink
            v-for="relation in question.relations"
            :key="`${relation.id}-${relation.relation_type}`"
            class="relation-card card"
            :to="`/questions/${relation.id}`"
          >
            <div class="row wrap gap-8">
              <span class="chip chip-accent">{{ relation.relation_type }}</span>
              <span class="chip">{{ relation.origin }}</span>
              <span class="chip">{{ relation.difficulty_label }}</span>
              <span v-if="relation.change_point" class="change-point small">变化点：{{ relation.change_point }}</span>
            </div>
            <p class="relation-stem"><MathText :text="relation.stem" /></p>
          </RouterLink>
        </div>
      </section>

      <section class="section">
        <div class="section-head">
          <h2 class="section-title">内容版本与审核</h2>
          <div class="row gap-8">
            <button class="btn btn-sm" :disabled="versionBusy" @click="saveVersion">保存当前版本</button>
            <button class="btn btn-sm" @click="auditFormOpen = !auditFormOpen">
              {{ auditFormOpen ? '取消' : '提交待审内容' }}
            </button>
          </div>
        </div>

        <div v-if="auditFormOpen" class="card card-pad audit-form">
          <textarea
            v-model="auditOutput"
            rows="4"
            placeholder="填写待审的解析文本，公式用 $...$ 包裹"
          />
          <div class="row wrap gap-8">
            <button class="btn btn-primary btn-sm" :disabled="auditBusy" @click="submitAudit">
              提交审核
            </button>
            <span class="muted small">审核通过后写入「解析」字段并自动生成版本快照</span>
          </div>
        </div>

        <div v-if="audits.length" class="card card-pad">
          <h3 class="mini-title">审核记录</h3>
          <ul class="audit-list">
            <li v-for="item in audits" :key="item.id">
              <div class="row wrap gap-8">
                <span
                  class="chip"
                  :class="item.status === 'approved' ? 'chip-green' : item.status === 'rejected' ? '' : 'chip-accent'"
                >
                  {{ item.status === 'approved' ? '已通过' : item.status === 'rejected' ? '已驳回' : '待审核' }}
                </span>
                <span class="chip">{{ item.source === 'ai' ? 'AI 生成' : '人工提交' }}</span>
                <span class="muted small">{{ item.created_at.slice(0, 16).replace('T', ' ') }}</span>
                <span v-if="item.reviewer_name" class="muted small">审核人：{{ item.reviewer_name }}</span>
                <template v-if="item.status === 'pending'">
                  <button class="btn btn-sm" :disabled="auditBusy" @click="reviewAudit(item, true)">通过</button>
                  <button class="btn btn-sm" :disabled="auditBusy" @click="reviewAudit(item, false)">驳回</button>
                </template>
              </div>
              <p class="audit-output"><MathText :text="item.output" /></p>
              <p v-if="item.review_note" class="muted small">意见：{{ item.review_note }}</p>
            </li>
          </ul>
        </div>

        <div class="card card-pad">
          <h3 class="mini-title">版本历史</h3>
          <p v-if="!versions.length" class="muted small">
            暂无版本记录，点「保存当前版本」建立基线。
          </p>
          <ul v-else class="version-list">
            <li v-for="version in versions" :key="version.id">
              <span class="version-no">v{{ version.version_no }}</span>
              <span class="version-note">{{ version.change_note || '未填写说明' }}</span>
              <span class="muted small">{{ version.created_at.slice(0, 16).replace('T', ' ') }}</span>
              <span v-if="version.editor_name" class="muted small">{{ version.editor_name }}</span>
              <button class="btn btn-sm" :disabled="versionBusy" @click="restoreTo(version)">回滚</button>
            </li>
          </ul>
        </div>
      </section>

      <p v-if="question.source" class="source-line small muted">
        试题来源：{{ sourceText }}
        <a v-if="sourceUrl" :href="sourceUrl" target="_blank" rel="noopener noreferrer">查看原仓库</a>
      </p>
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

.breadcrumb a:hover {
  color: var(--c-primary);
  text-decoration: underline;
}

.sep {
  color: var(--c-line-strong);
}

.detail-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  margin-bottom: 14px;
}

.stem-card {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.stem {
  font-size: 17px;
  line-height: 2;
}

.figures {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  justify-content: center;
}

.figure {
  display: flex;
  justify-content: center;
  margin: 0;
  padding: 12px;
  border: 1px solid var(--c-line);
  border-radius: 8px;
  background: #fff;
}

.figure img {
  max-width: 100%;
  max-height: 360px;
  height: auto;
}

.options {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 10px;
}

.option {
  display: flex;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid var(--c-line);
  border-radius: var(--radius-md);
  background: #fcfdfe;
}

.option-key {
  font-family: var(--font-mono);
  font-size: 13px;
  color: var(--c-primary);
  font-weight: 600;
  line-height: 1.9;
}

.option.selectable {
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.option.selectable:hover {
  border-color: var(--c-primary);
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

.geometry-block {
  margin: 12px 0;
}

.geometry-caption {
  margin-bottom: 6px;
}

.answer-panel {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.answer-panel a {
  color: var(--c-primary);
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

.answer-images {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}

.image-input {
  display: none;
}

.answer-image-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.answer-image-item {
  position: relative;
  width: 88px;
  height: 88px;
  border: 1px solid var(--c-line);
  border-radius: 8px;
  overflow: hidden;
  background: #fff;
}

.answer-image-item img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  cursor: zoom-in;
  display: block;
}

.image-remove {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 20px;
  height: 20px;
  border: none;
  border-radius: 50%;
  background: rgba(0, 0, 0, 0.55);
  color: #fff;
  font-size: 13px;
  line-height: 1;
  cursor: pointer;
}

.image-remove:hover {
  background: rgba(0, 0, 0, 0.75);
}

.ai-panel {
  background: linear-gradient(150deg, #f6fafd 0%, #ffffff 70%);
  border-color: #dde7f1;
}

.ai-score {
  font-size: 15px;
  margin-bottom: 8px;
}

.ai-score strong {
  font-size: 22px;
  color: var(--c-primary);
}

.ai-block {
  margin-top: 10px;
}

.ai-block ul {
  margin: 0;
  padding-left: 18px;
  line-height: 1.8;
  color: var(--c-ink-soft);
}

.ai-error {
  color: #b23c26;
}

.ai-error a {
  color: var(--c-primary);
  text-decoration: underline;
}

.result-banner {
  padding: 10px 16px;
  border-radius: var(--radius-md);
  font-size: 14px;
  background: var(--c-primary-soft);
  color: var(--c-ink-soft);
}

.result-banner.correct {
  background: #eaf6ec;
  color: #237a3c;
}

.result-banner.wrong {
  background: #fdeeea;
  color: #b23c26;
}

.action-bar {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding-top: 16px;
  border-top: 1px dashed var(--c-line);
}

.notice {
  color: var(--c-green);
}

.teacher-grade {
  margin-top: 14px;
  border-color: #d8eadf;
  background: linear-gradient(150deg, #f4faf6 0%, #ffffff 70%);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.teacher-score {
  font-size: 16px;
  color: var(--c-green);
  font-variant-numeric: tabular-nums;
}

.teacher-comment {
  font-size: 14px;
  line-height: 1.9;
  color: var(--c-ink-soft);
}

.reveal {
  display: flex;
  flex-direction: column;
  gap: 14px;
  margin-top: 18px;
}

.block-title {
  font-size: 16px;
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.block-index {
  font-family: var(--font-sans);
  font-size: 11px;
  letter-spacing: 0.08em;
  color: var(--c-primary);
  background: var(--c-primary-soft);
  border-radius: 4px;
  padding: 2px 7px;
}

.answer-card {
  background: linear-gradient(150deg, #f7fbf8 0%, #ffffff 60%);
  border-color: #d8eadf;
}

.answer-text {
  font-size: 18px;
  color: var(--c-green);
  font-weight: 600;
}

.body-text {
  font-size: 15px;
  line-height: 2;
  color: var(--c-ink-soft);
}

.board-card {
  background: #fbfaf6;
  border-color: #eee5d6;
}

.board-text {
  font-family: var(--font-serif);
  font-size: 16px;
  line-height: 2.1;
  padding-left: 16px;
  border-left: 3px solid #e2d3ba;
  color: #3c3830;
}

.two-col {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 14px;
}

.pitfall-card {
  border-color: #f0d9d5;
  background: linear-gradient(150deg, #fdf6f5 0%, #ffffff 70%);
}

.summary-card {
  border-color: #dde7f1;
  background: linear-gradient(150deg, #f6fafd 0%, #ffffff 70%);
}

.kp-link {
  transition: all 0.16s ease;
}

.kp-link:hover {
  background: var(--c-primary);
  color: #fff;
}

.relation-list {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(280px, 1fr));
  gap: 12px;
}

.relation-card {
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  transition: border-color 0.18s ease, transform 0.18s ease;
}

.relation-card:hover {
  border-color: #c8d6e5;
  transform: translateY(-1px);
}

.change-point {
  color: var(--c-muted);
}

.relation-stem {
  font-size: 14px;
  line-height: 1.8;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.source-line {
  margin-top: 24px;
  padding-top: 14px;
  border-top: 1px dashed var(--c-line);
}

.fade-enter-active,
.fade-leave-active {
  transition: opacity 0.2s ease, transform 0.2s ease;
}

.fade-enter-from,
.fade-leave-to {
  opacity: 0;
  transform: translateY(-4px);
}
.mini-title {
  margin: 0 0 8px;
  font-size: 14px;
  font-weight: 600;
}

.audit-form {
  display: flex;
  flex-direction: column;
  gap: 10px;
  margin-bottom: 12px;
}

.audit-form textarea {
  width: 100%;
  border: 1px solid var(--c-line, #e5e6eb);
  border-radius: 8px;
  padding: 10px 12px;
  font: inherit;
  line-height: 1.6;
  resize: vertical;
}

.audit-list,
.version-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.audit-list li {
  border-bottom: 1px dashed var(--c-line, #e5e6eb);
  padding-bottom: 10px;
}

.audit-list li:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}

.audit-output {
  margin: 6px 0 0;
  line-height: 1.7;
}

.version-list li {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  font-size: 13px;
}

.version-no {
  font-weight: 700;
  color: var(--c-primary, #1d4ed8);
}

.version-note {
  flex: 1;
  min-width: 160px;
}

.version-list .btn {
  margin-left: auto;
}

.section-row {
  justify-content: space-between;
  margin-bottom: 10px;
}

.section-row .block-title {
  margin-bottom: 0;
}

.ai-fold {
  margin-top: 12px;
  padding: 12px 14px;
  border: 1px dashed #dde7f1;
  border-radius: var(--radius-md);
  background: linear-gradient(150deg, #f6fafd 0%, #ffffff 70%);
}

.ai-fold summary {
  cursor: pointer;
}

.ai-variant {
  background: linear-gradient(150deg, #f7fbf8 0%, #ffffff 70%);
  border-color: #d8eadf;
}

.variant-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.variant-item {
  padding-bottom: 10px;
  border-bottom: 1px dashed var(--c-line);
}

.variant-item:last-child {
  padding-bottom: 0;
  border-bottom: 0;
}

.variant-item summary {
  cursor: pointer;
  color: var(--c-green);
}

.variant-options {
  list-style: none;
  margin: 6px 0;
  padding: 0;
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 6px;
  font-size: 14px;
  color: var(--c-ink-soft);
}
</style>
