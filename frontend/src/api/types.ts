import type { GeometrySpec } from '../components/geometry-spec'
import type { Geometry3DSpec } from '../components/geometry3d-spec'

export interface TagItem {
  id: number
  name: string
  category: string | null
}

export interface KnowledgePointBrief {
  id: number
  name: string
  level: number
}

export interface AuthUser {
  id: number
  username: string
  nickname: string | null
  role: string
  target_score: number | null
}

export interface AuthResponse {
  token: string
  user: AuthUser
}

export interface AnswerResult {
  id: number
  question_id: number
  answer: string | null
  is_correct: boolean | null
  auto_judged: boolean
  auto_collected: boolean
  review_stage: number | null
  next_review_at: string | null
  duration: number | null
  mode: string
  created_at: string
}

export interface OptionItem {
  key: string
  text: string
}

export interface QuestionBrief {
  id: number
  code: string
  origin: string
  stem: string
  options: OptionItem[] | null
  question_type: number
  difficulty: number
  year: number | null
  paper: string | null
  region: string | null
  stage: string | null
  score: number | null
  duration: number | null
  status: number
  // 所属学校：null 表示公共题库，非空表示校本题库的私有题目
  school_id: number | null
  primary_kp: KnowledgePointBrief | null
  tags: TagItem[]
  type_label: string
  difficulty_label: string
  source_label: string
}

export interface RelatedQuestion {
  id: number
  code: string
  origin: string
  stem: string
  difficulty: number
  relation_type: string
  change_point: string | null
  note: string | null
  difficulty_label: string
}

export interface QuestionDetail extends QuestionBrief {
  answer: string
  analysis: string | null
  board_content: string | null
  tips: string | null
  summary: string | null
  pitfalls: string | null
  source: string | null
  figure_urls: string[]
  geometry: GeometrySpec | null
  geometry3d: Geometry3DSpec | null
  knowledge_points: KnowledgePointBrief[]
  relations: RelatedQuestion[]
  is_favorite: boolean
  in_wrong_book: boolean
}

export interface PageResult<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface QuestionFilters {
  years: number[]
  papers: string[]
  regions: string[]
  stages: string[]
  origins: string[]
  knowledge_points: KnowledgePointBrief[]
}

export interface KPNode {
  id: number
  name: string
  code: string | null
  parent_id: number | null
  level: number
  sort_order: number
  exam_frequency: string | null
  literacy: string | null
  difficulty_range: string | null
  score_range: string | null
  exam_trend: string | null
  description: string | null
  question_count: number
  children: KPNode[]
}

export interface TopicSummary {
  id: number
  name: string
  parent_id: number | null
  parent_name: string | null
  module_name: string | null
  question_count: number
  difficulty_range: string | null
  exam_frequency: string | null
}

// 专题课程：考点定位信息 + 是否已建课程
export interface LessonSummary {
  kp_id: number
  kp_name: string
  module_name: string | null
  chapter_name: string | null
  question_count: number
  exam_frequency: string | null
  has_lesson: boolean
  updated_at: string | null
}

export interface LessonGroup {
  module_id: number
  module_name: string
  items: LessonSummary[]
}

export interface LessonSection {
  title: string
  content: string
}

// 课程例题/变式：题目摘要 + 答案、解析与配图
export interface LessonQuestion extends QuestionBrief {
  answer: string
  analysis: string | null
  figure_urls: string[]
}

export interface RelatedKP {
  kp_id: number
  kp_name: string
  question_count: number
  has_lesson: boolean
}

export interface LessonDetail {
  kp_id: number
  kp_name: string
  module_name: string | null
  chapter_name: string | null
  exam_frequency: string | null
  // 该考点子树题量
  practice_count: number
  objectives: string | null
  intro: string | null
  sections: LessonSection[]
  summary: string | null
  status: string
  updated_at: string | null
  examples: LessonQuestion[]
  variants: LessonQuestion[]
  related_kps: RelatedKP[]
}

export interface LessonUpdateInput {
  objectives?: string | null
  intro?: string | null
  sections?: LessonSection[] | null
  example_ids?: number[] | null
  variant_ids?: number[] | null
  summary?: string | null
  status?: string
}

// 保存结果：课程详情 + 被剔除的不存在题号
export interface LessonSaveResult extends LessonDetail {
  skipped_ids: number[]
}

export interface PaperGroup {
  year: number | null
  paper: string | null
  question_count: number
  total_score: number
  real_count: number
}

export interface HomeOverview {
  question_total: number
  real_total: number
  master_total: number
  variant_total: number
  kp_total: number
  paper_total: number
  year_span: number[]
  countdown_days: number
  daily_question: QuestionBrief | null
  high_freq_points: { id: number; name: string; question_count: number }[]
  modules: { id: number; name: string; question_count: number; child_count: number }[]
}

export interface WrongQuestionItem {
  id: number
  question_id: number
  reason: string | null
  retry_count: number
  mastery: number
  review_stage: number
  next_review_at: string | null
  due: boolean
  last_answered_at: string | null
  created_at: string
  question: QuestionBrief
}

export interface FavoriteItem {
  id: number
  question_id: number
  note: string | null
  created_at: string
  question: QuestionBrief
}

export interface MasteryItem {
  kp_id: number
  kp_name: string
  module_name: string | null
  total: number
  mastered: number
  rate: number
}

export interface AnswerItem {
  id: number
  question_id: number
  answer: string | null
  is_correct: boolean
  duration: number | null
  mode: string
  created_at: string
}

export interface StatsOverview {
  answered_total: number
  correct_total: number
  correct_rate: number
  wrong_total: number
  wrong_unmastered: number
  favorite_total: number
  mastery: MasteryItem[]
  recent_answers: AnswerItem[]
}

export interface WeakPointItem {
  kp_id: number
  kp_name: string
  module_name: string | null
  attempts: number
  correct: number
  // 正确率按 0—1 返回，无作答时为 null
  rate: number | null
  wrong_unmastered: number
  weak_score: number
}

export interface WeakPointList {
  items: WeakPointItem[]
  total: number
}

export interface LiteracyItem {
  name: string
  attempts: number
  correct: number
  rate: number | null
  wrong_unmastered: number
  level: '强' | '中' | '弱' | '未测'
}

export interface LiteracyList {
  items: LiteracyItem[]
}

// 智能推荐：每条推荐含题目、理由与所属 level3 考点名
export interface RecommendItem {
  question: QuestionBrief
  reason: string
  kp_name: string | null
}

export interface RecommendWeakKp {
  id: number
  name: string
  // 正确率按 0—1 返回，无作答时为空
  rate: number | null
}

export interface RecommendBasis {
  // 最近 30 条作答的正确率（0—1），无作答时为空
  accuracy: number | null
  target_difficulty: number
  answered_recent: number
  weak_kps: RecommendWeakKp[]
}

export interface RecommendResult {
  items: RecommendItem[]
  basis: RecommendBasis
}

// 自适应下一题：无题时 question 为 null，原因见 message
export interface AdaptiveResult {
  question: QuestionBrief | null
  difficulty: number
  reason: string
  message: string | null
}

export interface StudyPlan {
  id: number
  title: string
  stage: string | null
  target_score: number | null
  start_date: string | null
  end_date: string | null
  daily_goal: number | null
  progress: number
  status: string
  created_at: string
}

export interface Dictionaries {
  question_types: { value: number; label: string }[]
  difficulties: { value: number; label: string }[]
  question_status: { value: number; label: string }[]
  mastery: { value: number; label: string }[]
  kp_levels: { value: number; label: string }[]
  origins: string[]
  stages: string[]
  wrong_reasons: string[]
}

export type PaperVersion = 'question' | 'answer' | 'analysis'

export interface AssembleSectionInput {
  question_type: number
  count: number
  score_per_question?: number
}

export interface AssembleRequest {
  title: string
  subtitle?: string | null
  stage?: string | null
  duration?: number | null
  kp_ids?: number[]
  origins?: string[]
  year_from?: number | null
  year_to?: number | null
  paper?: string | null
  difficulty_min?: number | null
  difficulty_max?: number | null
  sections: AssembleSectionInput[]
}

export interface AssembleDraftSection {
  question_type: number
  type_label: string
  score_per_question: number
  requested: number
  questions: QuestionBrief[]
}

export interface AssembleDraft {
  title: string
  subtitle: string | null
  stage: string | null
  duration: number | null
  question_count: number
  total_score: number
  sections: AssembleDraftSection[]
  warnings: string[]
  config: Record<string, unknown>
}

export interface PaperSummary {
  id: number
  title: string
  subtitle: string | null
  stage: string | null
  duration: number | null
  total_score: number
  question_count: number
  status: string
  created_at: string
}

export interface PaperQuestion extends QuestionBrief {
  answer: string
  analysis: string | null
  board_content: string | null
  tips: string | null
  pitfalls: string | null
  summary: string | null
}

export interface PaperItem {
  id: number
  question_id: number
  question_type: number
  order_no: number
  score: number | null
  question: PaperQuestion
}

export interface PaperDetail extends PaperSummary {
  items: PaperItem[]
  config: Record<string, unknown> | null
}

export interface RealPaperQuestion extends PaperQuestion {
  figure_urls: string[]
}

export interface RealPaperSection {
  question_type: number
  type_label: string
  score: number
  has_score: boolean
  items: RealPaperQuestion[]
}

export interface RealPaperDetail {
  year: number
  paper: string | null
  title: string
  question_count: number
  total_score: number
  sections: RealPaperSection[]
}

export interface ExamResultItem {
  question_id: number
  code: string
  question_type: number
  is_correct: boolean | null
  user_answer: string | null
  standard_answer: string | null
  score: number
  earned: number
}

export interface ExamResult {
  record_id: number
  score: number
  total_score: number
  correct_count: number
  objective_count: number
  subjective_count: number
  wrong_collected: number
  duration: number
  results: ExamResultItem[]
}

export interface ExamRecord {
  id: number
  year: number | null
  paper: string | null
  score: number | null
  total_score: number | null
  duration: number | null
  created_at: string
}

// 成绩详情：逐题的作答原文、得分与批改意见
export interface ExamDetailItem {
  answer_id: number
  question_id: number
  code: string
  question_type: number
  type_label: string
  stem: string
  user_answer: string | null
  standard_answer: string | null
  analysis: string | null
  is_correct: boolean | null
  score: number | null
  max_score: number
  // auto 自动判分 / pending 待批改 / graded 已批改
  status: 'auto' | 'pending' | 'graded'
  comment: string | null
  grader_name: string | null
  reviewed_at: string | null
  image_urls: string[]
}

export interface ExamDetail {
  record: ExamRecord
  objective_count: number
  correct_count: number
  graded_count: number
  pending_count: number
  items: ExamDetailItem[]
}

// 教师查看学生成绩：学生条目
export interface StudentScoreItem {
  user_id: number
  name: string
  username: string
  record_count: number
  pending_count: number
  last_submitted_at: string | null
}

// 单题作答历史（含题目摘要、得分与评语）
export interface AnswerHistoryItem {
  id: number
  question_id: number
  question_code: string
  question_type: number
  type_label: string
  stem: string
  answer: string | null
  standard_answer: string | null
  is_correct: boolean | null
  score: number | null
  max_score: number
  comment: string | null
  mode: string
  duration: number | null
  created_at: string
}

export interface BlueprintColumn {
  question_type: number
  label: string
}

export interface BlueprintCell {
  question_type: number
  count: number
  score: number
}

export interface BlueprintRow {
  module_name: string
  total_count: number
  total_score: number
  cells: BlueprintCell[]
}

export interface BlueprintItem {
  order_no: number
  question_id: number
  code: string
  type_label: string
  score: number | null
  difficulty: number
  module_name: string
  kp_names: string[]
}

export interface BlueprintCheck {
  name: string
  expected: string
  actual: string
  passed: boolean
}

export interface PaperBlueprint {
  paper_id: number
  title: string
  question_count: number
  total_score: number
  columns: BlueprintColumn[]
  rows: BlueprintRow[]
  items: BlueprintItem[]
  checks: BlueprintCheck[]
  warnings: string[]
}

export interface AnswerSheetBlock {
  count: number
  score: number | null
}

export interface AnswerSheetSpec {
  paper_id: number
  title: string
  subtitle: string | null
  duration: number | null
  total_score: number
  single: AnswerSheetBlock
  multi: AnswerSheetBlock
  blank: AnswerSheetBlock
  solve_scores: number[]
  order: string[]
  warnings: string[]
}

export interface AuditItem {
  id: number
  question_id: number
  source: string
  model: string | null
  status: string
  output: string
  review_note: string | null
  reviewer_name: string | null
  created_at: string
  reviewed_at: string | null
}

export interface AuditQueueItem {
  id: number
  question_id: number
  question_code: string
  // 题干与待审正文由后端截断，仅用于列表摘要
  stem: string
  source: string
  model: string | null
  output: string
  created_at: string
  reviewer_name: string | null
}

export interface QuestionVersionItem {
  id: number
  question_id: number
  version_no: number
  change_note: string | null
  editor_name: string | null
  created_at: string
  snapshot: Record<string, unknown>
}

export interface AiProvider {
  key: string
  name: string
  base_url: string
  model: string
  apply_url: string
  docs_url: string
  steps: string[]
}

export interface AiSetting {
  provider: string
  model: string
  base_url: string
  api_key: string
  enabled: boolean
  updated_at: string | null
}

export interface AiGradeResult {
  score: number | null
  max_score: number
  points: string[]
  mistakes: string[]
  suggestion: string
  analysis: string
}

// AI 分步解析：audit_id 为对应的待审记录
export interface AiSolveResult {
  analysis: string
  audit_id: number
}

export interface AiVariantItem {
  stem: string
  // 选择题为 [{key, text}]，非选择题为 null
  options: OptionItem[] | null
  answer: string
  analysis: string
}

export interface AiVariantResult {
  items: AiVariantItem[]
  audit_ids: number[]
}

export interface PendingGradeItem {
  answer_id: number
  question_id: number
  question_code: string
  stem: string
  question_type: number
  type_label: string
  max_score: number
  user_answer: string | null
  student_name: string
  created_at: string
  // 作答来源：整卷（限时模拟交卷）/ 练习（单题作答）
  source: string
  // 整卷作答的试卷名（年份-卷别），练习作答为 null
  paper_title: string | null
  ai_suggestion: string | null
  ai_score: number | null
  // 批改时对照用：参考答案、解析与题目配图
  standard_answer: string
  analysis: string | null
  figure_urls: string[]
  // 学生上传的作答图片（看图给分）
  image_urls: string[]
}

export interface GradeResult {
  answer_id: number
  score: number
  comment: string | null
  grader_name: string
  reviewed_at: string
  // 整卷作答时重算后的整卷得分，练习作答为 null
  paper_score: number | null
}

// 已批改记录（批改历史表格）
export interface GradeHistoryItem {
  answer_id: number
  question_id: number
  question_code: string
  // 题干摘要，由后端截断
  stem: string
  student_name: string
  score: number
  max_score: number
  comment: string | null
  grader_name: string
  reviewed_at: string
  // 该次作答的图片，无图时为空数组
  image_urls: string[]
  // 作答来源：整卷 / 练习，整卷时附试卷名
  source: string
  paper_title: string | null
}

export interface GradeSummary {
  pending_total: number
  reviewed_total: number
  reviewed_today: number
  // 平均得分率按 0—1 返回，无数据时为 null
  average_score_rate: number | null
  // 待批改的整卷解答题数与单题练习解答题数
  exam_pending: number
  practice_pending: number
}

// 当前学生在某题上最近一条教师批改
export interface MyGradeItem {
  answer_id: number
  question_id: number
  score: number
  max_score: number
  comment: string | null
  grader_name: string
  reviewed_at: string
  // 本次作答上传的图片，无图时为空数组
  image_urls: string[]
}

export interface ClassSummary {
  id: number
  name: string
  description: string | null
  // 当前用户在该班的角色：owner（老师）/ student（学生）
  role: string
  owner_name: string | null
  member_count: number
  assignment_count: number
  // 仅班级创建者可见
  invite_code: string | null
  created_at: string
}

export interface ClassMemberItem {
  user_id: number
  name: string
  role: string
  joined_at: string
}

export interface AssignmentItem {
  id: number
  class_id: number
  class_name: string
  // 自建试卷作业的试卷 id；真题卷作业为 null
  paper_id: number | null
  paper_title: string
  title: string
  // custom 自建试卷 / real 真题卷
  kind: string
  real_year: number | null
  real_paper: string | null
  question_count: number
  total_score: number
  due_at: string | null
  created_at: string
  done_count: number
  member_count: number
  // done（已完成）/ pending（未完成）
  my_status: string
  my_submitted_at: string | null
  // 该卷在本班成员中待批改的解答题条数（自建试卷为 0）
  pending_grading: number
}

export interface AssignmentSubmissionItem {
  user_id: number | null
  user_name: string
  note: string | null
  duration: number | null
  submitted_at: string
}

export interface PendingMember {
  user_id: number
  name: string
  role: string
}

export interface AssignmentDetail extends AssignmentItem {
  submissions: AssignmentSubmissionItem[]
  pending_members: PendingMember[]
}

export interface ClassDetail extends ClassSummary {
  members: ClassMemberItem[]
  assignments: AssignmentItem[]
}

export interface SchoolSummary {
  id: number
  name: string
  // 当前用户在该校的角色：owner（管理员）/ member（成员）
  role: string
  owner_name: string | null
  member_count: number
  // 本校题目数（校本题库私有题）
  question_count: number
  invite_code: string | null
  created_at: string
}

export interface SchoolMemberItem {
  user_id: number
  name: string
  role: string
  joined_at: string
}

export interface SchoolTypeBucket {
  question_type: number
  label: string
  count: number
}

export interface SchoolDifficultyBucket {
  difficulty: number
  label: string
  count: number
}

// 最近导入的一条校本题：题号 + 题干摘要（后端截断）
export interface SchoolImportRecordItem {
  question_id: number
  code: string
  stem: string
  created_at: string
}

export interface SchoolDetail extends SchoolSummary {
  members: SchoolMemberItem[]
  type_dist: SchoolTypeBucket[]
  difficulty_dist: SchoolDifficultyBucket[]
  recent_imports: SchoolImportRecordItem[]
}

export interface SchoolImportSkipped {
  question_id: number
  reason: string
}

export interface SchoolImportResult {
  imported: number
  skipped: number
  // 新题 id
  ids: number[]
  skipped_reasons: SchoolImportSkipped[]
}

export interface ImportItem {
  id: number
  // 题号：源里能取到年份与卷别时生成，否则为 IMPORT-{批次}-{序号}
  code: string | null
  // 题干摘要，由后端截断
  stem: string
  question_type: number
  has_answer: boolean
  has_analysis: boolean
  // pending（待确认）/ imported（已入库）/ skipped（题号冲突跳过）/ error（解析或入库失败）
  status: string
  message: string | null
  question_id: number | null
}

export interface ImportBatch {
  id: number
  filename: string
  status: string
  total: number
  parsed: number
  failed: number
  imported: number
  skipped: number
  created_at: string
}

export interface ImportBatchDetail extends ImportBatch {
  items: ImportItem[]
  item_total: number
  page: number
  page_size: number
}

export interface ImportCommitResult {
  imported: number
  skipped: number
  errors: string[]
}

// 质量看板：难度/题型分布、年份与配图覆盖、缺失项与实测样本
export interface DifficultyBucket {
  difficulty: number
  count: number
}

export interface TypeBucket {
  question_type: number
  label: string
  count: number
}

export interface YearCoverage {
  min: number | null
  max: number | null
  years: number[]
  empty_years: number[]
}

export interface FigureCoverage {
  with_figure: number
  // 占比按 0—1 返回
  ratio: number
}

export interface AnswerStats {
  answered_questions: number
  measured_questions: number
}

export interface QualityOverview {
  question_total: number
  difficulty_dist: DifficultyBucket[]
  type_dist: TypeBucket[]
  year_coverage: YearCoverage
  figure_coverage: FigureCoverage
  answer_missing: number
  analysis_missing: number
  kp_unlinked: number
  answer_stats: AnswerStats
}

export interface QualityIssueItem {
  question_id: number
  code: string
  // 题干摘要，由后端截断
  stem_excerpt: string
  reason: string
}

export interface DifficultySuggestion {
  question_id: number
  code: string
  current: number
  suggested: number
  // 实测正确率 0—1
  accuracy: number
  sample: number
}

export interface CalibrateChange {
  question_id: number
  code: string
  old: number
  new: number
}

export interface CalibrateResult {
  // 实际写入的题数，dry_run 时恒为 0
  updated: number
  skipped: number
  changes: CalibrateChange[]
}

// 数据看板：题库规模、学习使用与今日运营三组指标
export interface BankStats {
  question_total: number
  real_total: number
  // 母题 + 变式合计
  variant_total: number
  kp_total: number
  // 配图覆盖率 0—1
  figure_ratio: number
  difficulty_dist: DifficultyBucket[]
}

export interface UsageStats {
  user_total: number
  active_users_7d: number
  answers_total: number
  answers_7d: number
  // 近 7 日客观作答正确率 0—1，无样本时为 null
  correct_rate_7d: number | null
  // 未掌握错题（含复习中）
  wrong_unmastered: number
  favorites_total: number
  exam_records_total: number
  // 模拟考试平均分，无记录时为 null
  exam_avg_score: number | null
  pending_grading: number
  pending_audit: number
  ai_users: number
}

export interface OpsStats {
  today_new_users: number
  today_answers: number
  today_active_users: number
  class_total: number
  assignment_total: number
  submission_total: number
  import_batches: number
}

export interface AnalyticsOverview {
  bank: BankStats
  usage: UsageStats
  ops: OpsStats
}

// 趋势的一日：日期与数量，作答序列附带答对数
export interface TrendPoint {
  date: string
  count: number
  correct?: number
}

export interface TrendsOut {
  days: number
  answer_series: TrendPoint[]
  user_series: TrendPoint[]
  exam_series: TrendPoint[]
}

export interface YearTopItem {
  year: number
  count: number
}

export interface PaperTopItem {
  paper: string
  count: number
}

export interface KpTopItem {
  id: number
  name: string
  count: number
  // 该考点实测正确率 0—1，无样本时为 null
  correct_rate: number | null
}

export interface WrongTopItem {
  question_id: number
  code: string
  wrong_count: number
}

export interface TopListsOut {
  year_top: YearTopItem[]
  paper_top: PaperTopItem[]
  kp_top: KpTopItem[]
  wrong_top: WrongTopItem[]
}

// 套餐与按量计费：四个版本统一预充值、按量扣费（金额单位：元）
export interface WalletItemPrice {
  code: string
  name: string
  unit: string
  group: string
  price: number
}

export interface WalletPlan {
  code: string
  name: string
  tagline: string
  // 开通赠送的体验金
  gift: number
  min_recharge: number
  // 余额提醒阈值
  threshold: number
  // 测试版单日调用上限，其他版本为 null
  daily_limit: number | null
  features: string[]
  sort: number
  items: WalletItemPrice[]
}

export interface WalletPriceMatrixItem {
  code: string
  name: string
  unit: string
  group: string
  // 各版本单价，null 表示该版本未开通
  prices: Record<string, number | null>
}

export interface WalletPlans {
  plans: WalletPlan[]
  items: WalletPriceMatrixItem[]
}

export interface WalletLedgerEntry {
  id: number
  // recharge / consume / refund / adjust
  entry_type: string
  entry_label: string
  item_code: string | null
  item_name: string | null
  unit: string | null
  quantity: number
  unit_price: number
  // 消费为负，充值 / 退回为正
  amount: number
  balance_after: number
  related_type: string | null
  related_id: number | null
  note: string | null
  created_at: string | null
}

export interface WalletInfo {
  plan: { code: string; name: string; tagline: string }
  balance: number
  frozen: number
  available: number
  low_balance: boolean
  threshold: number
  min_recharge: number
  // 测试版不可充值
  rechargeable: boolean
  daily_limit: number | null
  daily_used: number
  items: WalletItemPrice[]
  recent: WalletLedgerEntry[]
}

export interface WalletLedgerPage {
  total: number
  page: number
  page_size: number
  items: WalletLedgerEntry[]
}

export interface WalletStatementItem {
  item_code: string | null
  item_name: string | null
  unit: string | null
  times: number
  quantity: number
  // 消费金额（负）
  amount: number
}

export interface WalletStatement {
  month: string
  consumed: number
  recharged: number
  refunded: number
  net: number
  items: WalletStatementItem[]
}

// 知识追踪：单个 level3 考点的 BKT 掌握状态
export interface TracingStateItem {
  kp_id: number
  kp_name: string
  module_name: string | null
  // 掌握概率 0—1，无作答时为初始值 0.3
  prob: number
  attempts: number
  correct: number
  // 正确率 0—1，无作答时为 null
  accuracy: number | null
  updated_at: string | null
  level_label: '已掌握' | '较熟练' | '初步掌握' | '薄弱' | '未测'
}

// 模块平均掌握度
export interface TracingModuleItem {
  module_name: string
  avg_prob: number
  kp_count: number
}

export interface TracingState {
  items: TracingStateItem[]
  modules: TracingModuleItem[]
}

// 掌握曲线上的一个点：第几次作答与作答后的掌握概率
export interface CurvePoint {
  index: number
  date: string
  prob: number
  correct: boolean
}

export interface Curve {
  points: CurvePoint[]
  current: number
  attempts: number
  correct: number
}

export interface RebuildTracingResult {
  states: number
  snapshots: number
}
