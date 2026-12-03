/**
 * 与后端 DTO 一一对应的类型定义。
 * 后端统一返回 { success, data, error } 三字段。
 */

/** 错误详情：code 供程序判断，message 为中文提示 */
export interface ErrorInfo {
  code: string
  message: string
}

/** 后端统一返回格式 */
export interface ApiResponse<T = unknown> {
  success: boolean
  data: T | null
  error: ErrorInfo | null
}

/** 健康检查响应 */
export interface HealthInfo {
  status: string
  chat_model: string
  embedding_model: string
  /** 对话模型（DeepSeek）密钥是否已配置 */
  api_key_configured: boolean
  /** 向量模型（硅基流动）密钥是否已配置 */
  embedding_key_configured: boolean
}

/** 当前登录用户（后端 UserOut） */
export interface User {
  id: number
  username: string
  /** 角色：学生只能问答，管理员另可管理课程、资料与统计 */
  role: 'student' | 'admin'
  /** 显示名，注册时留空则等于用户名 */
  display_name: string
}

/** 课程（列表接口返回） */
export interface CourseSummary {
  id: number
  name: string
  description: string
  /** 资料总数 */
  document_count: number
  /** 已成功索引的资料数 */
  indexed_count: number
}

/** 引用来源（SSE sources 事件与 done 事件共用） */
export interface SourceItem {
  /** 编号，与回答正文中的 [1][2] 标注一一对应 */
  index: number
  document_id: number
  filename: string
  file_type: string
  location: number
  /** 中文定位文案，如「第 2 页」 */
  location_label: string
  section: string
  /** 余弦相似度（0~1） */
  score: number
  snippet: string
}

/** 流式问答请求体 */
export interface ChatStreamRequest {
  question: string
  session_id?: number | null
  course_id?: number | null
}

/** done 事件数据 */
export interface ChatDone {
  session_id: number
  message_id: number
  sources: SourceItem[]
  related_questions: string[]
}

/** 非流式问答响应（调试接口） */
export interface ChatReply {
  session_id: number
  message_id: number
  answer: string
  sources: SourceItem[]
}

/** 会话摘要（侧边栏列表项） */
export interface SessionSummary {
  id: number
  /** 标题 = 首问截断 */
  title: string
  message_count: number
  /** 最近一条消息的时间（ISO 字符串，带 UTC 时区） */
  last_active_at: string
}

/** 会话中的一条历史消息 */
export interface SessionMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  /** 引用来源（仅 assistant 消息有值） */
  sources: SourceItem[]
  created_at: string
}

/** 课程资料（资料库列表项） */
export interface DocumentItem {
  id: number
  course_id: number
  original_filename: string
  file_type: string
  file_size: number
  /** parsing 解析中 → indexed 已索引 / failed 失败 */
  status: 'parsing' | 'indexed' | 'failed'
  chunk_count: number
  /** failed 时是失败原因；indexed 时可能存解析警告 */
  error_message: string
  created_at: string
  updated_at: string
}

/** 统计总览（统计页数字卡片） */
export interface StatsOverview {
  course_count: number
  document_count: number
  indexed_document_count: number
  failed_document_count: number
  chunk_count: number
  session_count: number
  message_count: number
}

/** 单课程统计（统计页表格行） */
export interface CourseStats {
  course_id: number
  name: string
  document_count: number
  indexed_count: number
  chunk_count: number
}

/** 统计接口整体响应 */
export interface StatsData {
  overview: StatsOverview
  per_course: CourseStats[]
}
