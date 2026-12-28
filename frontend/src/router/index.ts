import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { hasApiBase, isNativeShell } from '../api/base'

// 与后端 require_teacher 保持一致的角色
const TEACHER_ROLES = ['teacher', 'admin']

const router = createRouter({
  history: createWebHistory(),
  scrollBehavior(to, _from, savedPosition) {
    if (savedPosition) return savedPosition
    if (to.hash) return { el: to.hash, top: 96, behavior: 'smooth' }
    return { top: 0 }
  },
  routes: [
    { path: '/', name: 'home', component: () => import('../views/HomeView.vue'), meta: { title: '首页' } },
    {
      path: '/questions',
      name: 'questions',
      component: () => import('../views/QuestionListView.vue'),
      meta: { title: '题库检索' },
    },
    {
      path: '/questions/:id(\\d+)',
      name: 'question-detail',
      component: () => import('../views/QuestionDetailView.vue'),
      meta: { title: '题目详情' },
    },
    {
      path: '/recommend',
      name: 'recommend',
      component: () => import('../views/RecommendView.vue'),
      meta: { title: '智能推荐', requiresAuth: true },
    },
    {
      path: '/knowledge',
      name: 'knowledge',
      component: () => import('../views/KnowledgeView.vue'),
      meta: { title: '知识体系' },
    },
    {
      path: '/topics',
      name: 'topics',
      component: () => import('../views/TopicsView.vue'),
      meta: { title: '题型专题' },
    },
    {
      path: '/lessons',
      name: 'lessons',
      component: () => import('../views/CourseListView.vue'),
      meta: { title: '专题课程' },
    },
    {
      path: '/lessons/:kpId(\\d+)',
      name: 'lesson-detail',
      component: () => import('../views/CourseDetailView.vue'),
      meta: { title: '专题课程' },
    },
    {
      path: '/papers',
      name: 'papers',
      component: () => import('../views/PapersView.vue'),
      meta: { title: '真题卷库' },
    },
    {
      path: '/papers/assemble',
      name: 'paper-assemble',
      component: () => import('../views/PaperAssembleView.vue'),
      meta: { title: '智能组卷', requiresAuth: true },
    },
    {
      path: '/papers/custom/:id(\\d+)',
      name: 'paper-detail',
      component: () => import('../views/PaperDetailView.vue'),
      meta: { title: '我的试卷' },
    },
    {
      path: '/papers/custom/:id(\\d+)/print',
      name: 'paper-print',
      component: () => import('../views/PaperPrintView.vue'),
      meta: { title: '试卷打印' },
    },
    {
      path: '/papers/custom/:id(\\d+)/blueprint',
      name: 'paper-blueprint',
      component: () => import('../views/PaperBlueprintView.vue'),
      meta: { title: '双向细目表' },
    },
    {
      path: '/papers/custom/:id(\\d+)/answer-sheet',
      name: 'paper-answer-sheet',
      component: () => import('../views/PaperAnswerSheetView.vue'),
      meta: { title: '答题卡' },
    },
    {
      path: '/papers/real',
      name: 'paper-preview',
      component: () => import('../views/PaperPreviewView.vue'),
      meta: { title: '整卷预览' },
    },
    {
      path: '/exams/run',
      name: 'exam-run',
      component: () => import('../views/ExamView.vue'),
      meta: { title: '限时模拟', requiresAuth: true },
    },
    {
      path: '/exams',
      name: 'exam-records',
      component: () => import('../views/ExamRecordsView.vue'),
      meta: { title: '模拟成绩', requiresAuth: true },
    },
    {
      path: '/exams/:id(\\d+)',
      name: 'exam-detail',
      component: () => import('../views/ExamDetailView.vue'),
      meta: { title: '成绩详情', requiresAuth: true },
    },
    {
      path: '/models',
      name: 'models',
      component: () => import('../views/ModelsView.vue'),
      meta: { title: '母题变式' },
    },
    {
      path: '/favorites',
      name: 'favorites',
      component: () => import('../views/FavoritesView.vue'),
      meta: { title: '我的收藏', requiresAuth: true },
    },
    {
      path: '/wrong',
      name: 'wrong',
      component: () => import('../views/WrongBookView.vue'),
      meta: { title: '错题本', requiresAuth: true },
    },
    {
      path: '/teacher',
      name: 'teacher-workbench',
      component: () => import('../views/TeacherWorkbenchView.vue'),
      meta: { title: '教师工作台', requiresAuth: true, requiresTeacher: true },
    },
    {
      path: '/grading',
      name: 'grading',
      component: () => import('../views/GradingView.vue'),
      meta: { title: '教师批改', requiresAuth: true, requiresTeacher: true },
    },
    {
      path: '/grading/students',
      name: 'grading-students',
      component: () => import('../views/StudentScoresView.vue'),
      meta: { title: '学生成绩', requiresAuth: true, requiresTeacher: true },
    },
    {
      path: '/quality',
      name: 'quality',
      component: () => import('../views/QualityView.vue'),
      meta: { title: '质量看板', requiresAuth: true, requiresTeacher: true },
    },
    {
      path: '/dashboard',
      name: 'dashboard',
      component: () => import('../views/DashboardView.vue'),
      meta: { title: '数据看板', requiresAuth: true, requiresTeacher: true },
    },
    {
      path: '/imports',
      name: 'imports',
      component: () => import('../views/ImportView.vue'),
      meta: { title: '题目导入', requiresAuth: true, requiresTeacher: true },
    },
    {
      path: '/classes',
      name: 'classes',
      component: () => import('../views/ClassesView.vue'),
      meta: { title: '班级作业', requiresAuth: true },
    },
    {
      path: '/classes/:id(\\d+)',
      name: 'class-detail',
      component: () => import('../views/ClassDetailView.vue'),
      meta: { title: '班级详情', requiresAuth: true },
    },
    {
      path: '/assignments',
      name: 'assignments',
      component: () => import('../views/AssignmentsView.vue'),
      meta: { title: '我的作业', requiresAuth: true },
    },
    {
      path: '/schools',
      name: 'schools',
      component: () => import('../views/SchoolsView.vue'),
      meta: { title: '校本题库', requiresAuth: true },
    },
    {
      path: '/schools/:id(\\d+)',
      name: 'school-detail',
      component: () => import('../views/SchoolDetailView.vue'),
      meta: { title: '学校详情', requiresAuth: true },
    },
    {
      path: '/plan',
      name: 'plan',
      component: () => import('../views/PlanView.vue'),
      meta: { title: '学习计划', requiresAuth: true },
    },
    {
      path: '/answers/history',
      name: 'answer-history',
      component: () => import('../views/AnswerHistoryView.vue'),
      meta: { title: '作答历史', requiresAuth: true },
    },
    {
      path: '/plan/report',
      name: 'study-report',
      component: () => import('../views/ReportView.vue'),
      meta: { title: '学习报告', requiresAuth: true },
    },
    {
      path: '/plan/weak-points',
      name: 'weak-points',
      component: () => import('../views/WeakPointsView.vue'),
      meta: { title: '薄弱点清单', requiresAuth: true },
    },
    {
      path: '/tracing',
      name: 'tracing',
      component: () => import('../views/TracingView.vue'),
      meta: { title: '知识追踪', requiresAuth: true },
    },
    {
      path: '/settings/ai',
      name: 'ai-settings',
      component: () => import('../views/AiSettingsView.vue'),
      meta: { title: 'AI 设置' },
    },
    {
      path: '/connect',
      name: 'connect',
      component: () => import('../views/ConnectView.vue'),
      meta: { title: '连接服务器' },
    },
    { path: '/login', name: 'login', component: () => import('../views/LoginView.vue'), meta: { title: '登录' } },
    { path: '/:pathMatch(.*)*', name: 'not-found', component: () => import('../views/NotFoundView.vue') },
  ],
})

router.beforeEach(async (to) => {
  // 桌面端与安卓端首次启动必须先设置服务器地址
  if (isNativeShell && !hasApiBase() && to.name !== 'connect') {
    return { name: 'connect' }
  }
  const auth = useAuthStore()
  if (!auth.ready) {
    await auth.fetchMe()
  }
  if (to.meta.requiresAuth && !auth.isLoggedIn) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  // 教师端页面（批改、质量、数据看板、导入）只对教师/管理员开放，学生直接输 URL 也进不去
  if (to.meta.requiresTeacher && !TEACHER_ROLES.includes(auth.user?.role ?? '')) {
    return { name: 'home' }
  }
  return true
})

router.afterEach((to) => {
  const title = (to.meta.title as string | undefined) ?? ''
  document.title = title ? `${title} · 数学题库` : '数学题库'
})

export default router
