import { http } from './client'
import type {
  AdaptiveResult,
  AiGradeResult,
  AiProvider,
  AiSetting,
  AiSolveResult,
  AiVariantResult,
  AnalyticsOverview,
  AnswerHistoryItem,
  AnswerResult,
  AnswerSheetSpec,
  AssembleDraft,
  AssembleRequest,
  AssignmentDetail,
  AssignmentItem,
  AssignmentSubmissionItem,
  AuditItem,
  AuditQueueItem,
  AuthResponse,
  AuthUser,
  CalibrateResult,
  ClassDetail,
  ClassSummary,
  Curve,
  Dictionaries,
  DifficultySuggestion,
  ExamDetail,
  ExamRecord,
  ExamResult,
  FavoriteItem,
  GradeHistoryItem,
  GradeResult,
  GradeSummary,
  HomeOverview,
  ImportBatch,
  ImportBatchDetail,
  ImportCommitResult,
  KPNode,
  LessonDetail,
  LessonGroup,
  LessonSaveResult,
  LessonUpdateInput,
  LiteracyList,
  MyGradeItem,
  PageResult,
  PaperDetail,
  PaperBlueprint,
  PaperGroup,
  PaperSummary,
  PendingGradeItem,
  QualityIssueItem,
  QualityOverview,
  QuestionBrief,
  QuestionDetail,
  QuestionFilters,
  QuestionVersionItem,
  RealPaperDetail,
  RebuildTracingResult,
  RecommendResult,
  SchoolDetail,
  SchoolImportResult,
  SchoolSummary,
  StatsOverview,
  StudentScoreItem,
  StudyPlan,
  TopicSummary,
  TopListsOut,
  TracingState,
  TrendsOut,
  WalletInfo,
  WalletLedgerPage,
  WalletPlans,
  WalletStatement,
  WeakPointList,
  WrongQuestionItem,
} from './types'

export interface QuestionQueryParams {
  keyword?: string
  year?: number
  year_from?: number
  year_to?: number
  paper?: string
  region?: string
  origin?: string
  stage?: string
  question_type?: number
  difficulty?: number
  difficulty_min?: number
  difficulty_max?: number
  kp_id?: number
  tag?: string
  // 范围：all 全部可见 / public 仅公共 / school 仅校本
  scope?: 'all' | 'public' | 'school'
  sort?: string
  page?: number
  page_size?: number
}

export const api = {
  login: (username: string, password: string) =>
    http.post<AuthResponse>('/auth/login', { username, password }).then((r) => r.data),

  register: (payload: { username: string; password: string; nickname?: string }) =>
    http.post<AuthResponse>('/auth/register', payload).then((r) => r.data),

  getMe: () => http.get<AuthUser>('/auth/me').then((r) => r.data),

  submitAnswer: (payload: {
    question_id: number
    answer?: string | null
    is_correct?: boolean | null
    duration?: number
    mode?: string
    image_urls?: string[]
  }) => http.post<AnswerResult>('/answers', payload).then((r) => r.data),

  // 单题作答历史：带题目摘要、得分与教师评语
  listAnswerHistory: (params: { page?: number; page_size?: number }) =>
    http.get<PageResult<AnswerHistoryItem>>('/answers/history', { params }).then((r) => r.data),

  // 解答题作答图片：前端压成 JPEG dataURL 后提交，后端解码落盘并返回站内 URL
  uploadAnswerImage: (dataUrl: string) =>
    http.post<{ url: string }>('/uploads/answer-image', { data_url: dataUrl }).then((r) => r.data),

  getHome: () => http.get<HomeOverview>('/home').then((r) => r.data),

  listQuestions: (params: QuestionQueryParams) =>
    http.get<PageResult<QuestionBrief>>('/questions', { params }).then((r) => r.data),

  getQuestion: (id: number) => http.get<QuestionDetail>(`/questions/${id}`).then((r) => r.data),

  getQuestionAudits: (id: number) =>
    http.get<AuditItem[]>(`/questions/${id}/audits`).then((r) => r.data),

  // 全局待审内容队列：教师工作台按状态筛选与分页查看
  getAuditQueue: (params: { status?: string; page?: number; page_size?: number }) =>
    http.get<PageResult<AuditQueueItem>>('/audits', { params }).then((r) => r.data),

  submitAudit: (id: number, payload: { output: string; source?: string; model?: string | null }) =>
    http.post<AuditItem>(`/questions/${id}/audits`, payload).then((r) => r.data),

  reviewAudit: (
    auditId: number,
    payload: { approve: boolean; note?: string | null; apply?: boolean; target?: string },
  ) => http.post<AuditItem>(`/audits/${auditId}/review`, payload).then((r) => r.data),

  getQuestionVersions: (id: number) =>
    http.get<QuestionVersionItem[]>(`/questions/${id}/versions`).then((r) => r.data),

  saveQuestionVersion: (id: number, note?: string | null) =>
    http.post<QuestionVersionItem>(`/questions/${id}/versions`, { note }).then((r) => r.data),

  restoreQuestionVersion: (versionId: number) =>
    http.post<QuestionVersionItem>(`/versions/${versionId}/restore`).then((r) => r.data),

  getFilters: () => http.get<QuestionFilters>('/questions/filters').then((r) => r.data),

  getKnowledgeTree: () => http.get<KPNode[]>('/knowledge-points/tree').then((r) => r.data),

  getTopics: (moduleId?: number) =>
    http.get<TopicSummary[]>('/topics', { params: moduleId ? { module_id: moduleId } : {} }).then((r) => r.data),

  // 专题课程：列表按模块分组，详情含例题/变式与同章考点
  getLessons: (moduleId?: number) =>
    http.get<LessonGroup[]>('/lessons', { params: moduleId ? { module_id: moduleId } : {} }).then((r) => r.data),

  getLesson: (kpId: number) => http.get<LessonDetail>(`/lessons/${kpId}`).then((r) => r.data),

  saveLesson: (kpId: number, payload: LessonUpdateInput) =>
    http.put<LessonSaveResult>(`/lessons/${kpId}`, payload).then((r) => r.data),

  generateLesson: (kpId: number, overwrite = false) =>
    http
      .post<LessonDetail>(`/lessons/${kpId}/generate`, null, { params: { overwrite } })
      .then((r) => r.data),

  getPapers: (year?: number) =>
    http.get<PaperGroup[]>('/papers', { params: year ? { year } : {} }).then((r) => r.data),

  getRealPaper: (year: number, paper?: string | null) =>
    http
      .get<RealPaperDetail>('/papers/real', { params: { year, paper: paper ?? undefined } })
      .then((r) => r.data),

  submitExam: (payload: {
    year: number
    paper: string
    duration: number
    answers: { question_id: number; answer: string | null }[]
  }) => http.post<ExamResult>('/exams/submit', payload).then((r) => r.data),

  listExamRecords: () => http.get<ExamRecord[]>('/exams/records').then((r) => r.data),

  // 成绩详情：逐题作答原文、得分与评语
  getExamRecord: (recordId: number) =>
    http.get<ExamDetail>(`/exams/records/${recordId}`).then((r) => r.data),

  // 教师查看学生成绩：学生列表与该生整卷成绩
  getGradingStudents: () => http.get<StudentScoreItem[]>('/grading/students').then((r) => r.data),

  getStudentRecords: (studentId: number) =>
    http.get<ExamRecord[]>(`/grading/students/${studentId}/records`).then((r) => r.data),

  getDictionaries: () => http.get<Dictionaries>('/meta/dictionaries').then((r) => r.data),

  listWrongQuestions: (params: {
    mastery?: number
    reason?: string
    due_only?: boolean
    page?: number
    page_size?: number
  }) => http.get<PageResult<WrongQuestionItem>>('/wrong-questions', { params }).then((r) => r.data),

  addWrongQuestion: (questionId: number, reason?: string) =>
    http.post<WrongQuestionItem>('/wrong-questions', { question_id: questionId, reason }).then((r) => r.data),

  updateWrongQuestion: (id: number, payload: { reason?: string; mastery?: number; retry?: boolean }) =>
    http.patch<WrongQuestionItem>(`/wrong-questions/${id}`, payload).then((r) => r.data),

  removeWrongQuestion: (id: number) => http.delete(`/wrong-questions/${id}`).then((r) => r.data),

  listFavorites: (params: { keyword?: string; page?: number; page_size?: number }) =>
    http.get<PageResult<FavoriteItem>>('/favorites', { params }).then((r) => r.data),

  addFavorite: (questionId: number, note?: string) =>
    http.post<FavoriteItem>('/favorites', { question_id: questionId, note }).then((r) => r.data),

  updateFavorite: (id: number, note: string) =>
    http.patch<FavoriteItem>(`/favorites/${id}`, { note }).then((r) => r.data),

  removeFavorite: (id: number) => http.delete(`/favorites/${id}`).then((r) => r.data),

  getStats: () => http.get<StatsOverview>('/stats/overview').then((r) => r.data),

  // 薄弱点清单按考点聚合作答正确率与未掌握错题，能力维度按考点素养标注汇总
  getWeakPoints: (limit = 20) =>
    http.get<WeakPointList>('/stats/weak-points', { params: { limit } }).then((r) => r.data),

  getLiteracyStats: () => http.get<LiteracyList>('/stats/literacy').then((r) => r.data),

  // 智能推荐：今日推荐按薄弱考点与目标难度出题，自适应按上一题对错调整难度
  getDailyRecommend: (limit = 10) =>
    http.get<RecommendResult>('/recommend/daily', { params: { limit } }).then((r) => r.data),

  getAdaptiveNext: (params: {
    kp_id?: number | null
    difficulty?: number
    exclude_ids?: number[]
    last_correct?: boolean | null
  }) => http.post<AdaptiveResult>('/recommend/adaptive', params).then((r) => r.data),

  listPlans: () => http.get<StudyPlan[]>('/study-plans').then((r) => r.data),

  createPlan: (payload: Partial<StudyPlan>) =>
    http.post<StudyPlan>('/study-plans', payload).then((r) => r.data),

  updatePlan: (id: number, progress: number) =>
    http.patch<StudyPlan>(`/study-plans/${id}`, null, { params: { progress } }).then((r) => r.data),

  removePlan: (id: number) => http.delete(`/study-plans/${id}`).then((r) => r.data),

  previewAssemble: (payload: AssembleRequest) =>
    http.post<AssembleDraft>('/papers/assemble/preview', payload).then((r) => r.data),

  listPapers: () => http.get<PaperSummary[]>('/papers/custom').then((r) => r.data),

  getPaper: (id: number) => http.get<PaperDetail>(`/papers/custom/${id}`).then((r) => r.data),

  getPaperBlueprint: (id: number) =>
    http.get<PaperBlueprint>(`/papers/custom/${id}/blueprint`).then((r) => r.data),

  getAnswerSheet: (id: number) =>
    http.get<AnswerSheetSpec>(`/papers/custom/${id}/answer-sheet`).then((r) => r.data),

  savePaper: (payload: {
    title: string
    subtitle?: string | null
    stage?: string | null
    duration?: number | null
    items: { question_id: number; score: number | null }[]
    config?: Record<string, unknown> | null
  }) => http.post<PaperDetail>('/papers/custom', payload).then((r) => r.data),

  deletePaper: (id: number) => http.delete(`/papers/custom/${id}`).then((r) => r.data),

  updatePaperItem: (paperId: number, itemId: number, score: number) =>
    http.patch<PaperDetail>(`/papers/custom/${paperId}/items/${itemId}`, { score }).then((r) => r.data),

  removePaperItem: (paperId: number, itemId: number) =>
    http.delete<PaperDetail>(`/papers/custom/${paperId}/items/${itemId}`).then((r) => r.data),

  getAiProviders: () => http.get<AiProvider[]>('/ai/providers').then((r) => r.data),

  getAiSetting: () => http.get<AiSetting>('/ai/settings').then((r) => r.data),

  saveAiSetting: (payload: {
    provider: string
    api_key?: string
    model: string
    base_url: string
    enabled: boolean
  }) => http.put<AiSetting>('/ai/settings', payload).then((r) => r.data),

  // 测试连接会真的发一次模型请求，放宽超时
  testAiSetting: () =>
    http.post<{ ok: boolean; message: string }>('/ai/settings/test', null, { timeout: 30000 }).then((r) => r.data),

  aiGrade: (payload: { question_id: number; answer: string; max_score?: number | null }) =>
    http.post<AiGradeResult>('/ai/grade', payload, { timeout: 120000 }).then((r) => r.data),

  // 分步解析与变式题生成长文本耗时更久，超时同样放宽到 120s
  aiSolve: (questionId: number) =>
    http
      .post<AiSolveResult>(`/ai/solve/${questionId}`, null, { timeout: 120000 })
      .then((r) => r.data),

  aiVariant: (questionId: number, count = 1) =>
    http
      .post<AiVariantResult>(`/ai/variant/${questionId}`, { count }, { timeout: 120000 })
      .then((r) => r.data),

  // 教师人工批改：待批改队列、给分、批改历史与统计
  getPendingGrades: (params: {
    page?: number
    page_size?: number
    question_type?: number
    keyword?: string
    // 按整卷筛选：paper 形如 2023-天津卷，paper_record_id 精确匹配某次成绩
    paper?: string
    paper_record_id?: number
  }) => http.get<PageResult<PendingGradeItem>>('/grading/pending', { params }).then((r) => r.data),

  gradeAnswer: (answerId: number, payload: { score: number; comment?: string | null }) =>
    http.post<GradeResult>(`/grading/${answerId}`, payload).then((r) => r.data),

  getGradingHistory: (params: {
    page?: number
    page_size?: number
    question_type?: number
    keyword?: string
    paper?: string
    paper_record_id?: number
  }) => http.get<PageResult<GradeHistoryItem>>('/grading/history', { params }).then((r) => r.data),

  getGradingSummary: () => http.get<GradeSummary>('/grading/summary').then((r) => r.data),

  // 学生在题目页查看自己的教师评分，未批改时返回 null
  getMyGrade: (questionId: number) =>
    http
      .get<MyGradeItem | null>('/grading/mine', { params: { question_id: questionId } })
      .then((r) => r.data),

  // 班级作业：建班、邀请码加入、按试卷布置作业、完成标记与提交名单
  getClasses: () => http.get<ClassSummary[]>('/classes').then((r) => r.data),

  createClass: (payload: { name: string; description?: string | null }) =>
    http.post<ClassSummary>('/classes', payload).then((r) => r.data),

  getClassDetail: (id: number) =>
    http.get<ClassDetail>(`/classes/${id}`).then((r) => r.data),

  joinClass: (inviteCode: string) =>
    http.post<ClassSummary>('/classes/join', { invite_code: inviteCode }).then((r) => r.data),

  // 布置作业：自建试卷（paper_id）与真题卷（real_year + real_paper）二选一
  createAssignment: (
    classId: number,
    payload: {
      paper_id?: number | null
      real_year?: number | null
      real_paper?: string | null
      title?: string | null
      due_at?: string | null
    },
  ) => http.post<AssignmentItem>(`/classes/${classId}/assignments`, payload).then((r) => r.data),

  getAssignments: () => http.get<AssignmentItem[]>('/assignments').then((r) => r.data),

  getAssignmentDetail: (id: number) =>
    http.get<AssignmentDetail>(`/assignments/${id}`).then((r) => r.data),

  submitAssignment: (id: number, payload: { note?: string | null; duration?: number | null }) =>
    http.post<AssignmentSubmissionItem>(`/assignments/${id}/submit`, payload).then((r) => r.data),

  // 校本题库：建校、邀请码加入、从主库导入校本题与删除校本题
  getSchools: () => http.get<SchoolSummary[]>('/schools').then((r) => r.data),

  createSchool: (payload: { name: string }) =>
    http.post<SchoolSummary>('/schools', payload).then((r) => r.data),

  joinSchool: (inviteCode: string) =>
    http.post<SchoolSummary>('/schools/join', { invite_code: inviteCode }).then((r) => r.data),

  getSchoolDetail: (id: number) => http.get<SchoolDetail>(`/schools/${id}`).then((r) => r.data),

  importToSchool: (id: number, questionIds: number[]) =>
    http
      .post<SchoolImportResult>(`/schools/${id}/import`, { question_ids: questionIds })
      .then((r) => r.data),

  removeSchoolQuestion: (schoolId: number, questionId: number) =>
    http.delete(`/schools/${schoolId}/questions/${questionId}`).then((r) => r.data),

  getSchoolQuestions: (
    schoolId: number,
    params: { page?: number; page_size?: number; question_type?: number; difficulty?: number },
  ) =>
    http
      .get<PageResult<QuestionBrief>>(`/schools/${schoolId}/questions`, { params })
      .then((r) => r.data),

  // 在线批量导入：LaTeX 文本解析成草稿批次，确认后写入题库
  createImport: (payload: { filename: string; content: string }) =>
    http.post<ImportBatchDetail>('/imports', payload, { timeout: 60000 }).then((r) => r.data),

  listImports: (params: { page?: number; page_size?: number }) =>
    http.get<PageResult<ImportBatch>>('/imports', { params }).then((r) => r.data),

  getImport: (id: number, params: { page?: number; page_size?: number } = {}) =>
    http.get<ImportBatchDetail>(`/imports/${id}`, { params }).then((r) => r.data),

  commitImport: (id: number) =>
    http.post<ImportCommitResult>(`/imports/${id}/commit`, null, { timeout: 60000 }).then((r) => r.data),

  deleteImport: (id: number) => http.delete<{ detail: string }>(`/imports/${id}`).then((r) => r.data),

  // 质量看板：概况、异常清单（按类型分页）、难度建议与按实测校准（默认只预览）
  getQualityOverview: () => http.get<QualityOverview>('/quality/overview').then((r) => r.data),

  getQualityIssues: (params: { kind: string; page?: number; page_size?: number }) =>
    http.get<PageResult<QualityIssueItem>>('/quality/issues', { params }).then((r) => r.data),

  getDifficultySuggestions: (limit = 50) =>
    http
      .get<DifficultySuggestion[]>('/quality/difficulty-suggestions', { params: { limit } })
      .then((r) => r.data),

  calibrateDifficulty: (payload: { question_ids: number[]; dry_run?: boolean }) =>
    http.post<CalibrateResult>('/quality/calibrate', payload, { timeout: 30000 }).then((r) => r.data),

  // 数据看板：概况（题库/使用/运营）、按日趋势与 Top 榜，均只读统计
  getAnalyticsOverview: () =>
    http.get<AnalyticsOverview>('/analytics/overview').then((r) => r.data),

  getAnalyticsTrends: (days = 14) =>
    http.get<TrendsOut>('/analytics/trends', { params: { days } }).then((r) => r.data),

  getAnalyticsTop: (limit = 10) =>
    http.get<TopListsOut>('/analytics/top', { params: { limit } }).then((r) => r.data),

  // 套餐与按量计费：四版套餐公开，充值/切换版本/流水/账单需登录
  getPlans: () => http.get<WalletPlans>('/billing/plans').then((r) => r.data),

  getMyBilling: () => http.get<WalletInfo>('/billing/me').then((r) => r.data),

  rechargeWallet: (amount: number) =>
    http.post<WalletInfo>('/billing/recharge', { amount }).then((r) => r.data),

  changeWalletPlan: (planCode: string) =>
    http.post<WalletInfo>('/billing/plan', { plan_code: planCode }).then((r) => r.data),

  getWalletLedger: (params: { page?: number; page_size?: number; item_code?: string; month?: string } = {}) =>
    http.get<WalletLedgerPage>('/billing/ledger', { params }).then((r) => r.data),

  getWalletStatement: (month?: string) =>
    http.get<WalletStatement>('/billing/statement', { params: { month } }).then((r) => r.data),

  // 知识追踪：考点掌握概率（可选按模块过滤）、单考点曲线与按历史作答重建
  getTracingState: (moduleId?: number) =>
    http
      .get<TracingState>('/tracing/state', { params: moduleId ? { module_id: moduleId } : {} })
      .then((r) => r.data),

  getTracingCurve: (kpId: number) =>
    http.get<Curve>(`/tracing/curve/${kpId}`).then((r) => r.data),

  rebuildTracing: () =>
    http.post<RebuildTracingResult>('/tracing/rebuild').then((r) => r.data),
}
