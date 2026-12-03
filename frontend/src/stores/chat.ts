/**
 * 聊天状态：消息列表、流式状态、当前会话与引用来源、历史会话侧栏。
 *
 * 流式期间状态机：idle → streaming → done / error → idle。
 * 生成中禁用输入框、显示「停止」按钮（AbortController 中止 fetch）。
 * 会话 id 由后端在首次提问时创建，经 sources / done 事件回传；
 * 历史会话经 openSession 从后端装载（刷新页面后可恢复）。
 */
import { defineStore } from 'pinia'
import { reactive, ref } from 'vue'

import { askStream } from '@/api/chat'
import { deleteSession, getSessionMessages, listSessions } from '@/api/sessions'

import type { ChatDone, ChatStreamRequest, SessionSummary, SourceItem } from '@/types/api'

/** 一条聊天消息（前端视图模型） */
export interface ChatMessage {
  /** 落库前的本地临时 id；done 事件后换成后端 message_id */
  id: number
  role: 'user' | 'assistant'
  content: string
  /** 模型推理过程（仅本次流式期间有；历史消息不持久化思考内容） */
  thinking: string
  /** 引用来源（仅 assistant） */
  sources: SourceItem[]
  /** 相似问题推荐（仅最后一条 assistant 消息） */
  related: string[]
  /** 出错提示（非空时按错误样式展示） */
  error: string | null
}

export const useChatStore = defineStore('chat', () => {
  const messages = ref<ChatMessage[]>([])
  const streaming = ref(false)
  const statusLabel = ref('')
  const sessionId = ref<number | null>(null)
  const courseId = ref<number | null>(null)
  const sessions = ref<SessionSummary[]>([])

  let controller: AbortController | null = null
  let nextLocalId = 1

  /** 发送问题并流式接收回答 */
  async function send(question: string): Promise<void> {
    if (streaming.value || !question.trim()) return

    streaming.value = true
    statusLabel.value = '正在理解问题…'
    controller = new AbortController()

    messages.value.push({
      id: nextLocalId++,
      role: 'user',
      content: question.trim(),
      thinking: '',
      sources: [],
      related: [],
      error: null,
    })
    // 必须是响应式对象：流式期间 onThinking/onToken 直接累加 thinking/content，
    // 普通对象的属性修改 Vue 感知不到，所有内容会挤在最后一次渲染才出现
    //（打字机效果因此从未真正生效过——这是 P8 修的核心 bug）。
    const assistant = reactive<ChatMessage>({
      id: nextLocalId++,
      role: 'assistant',
      content: '',
      thinking: '',
      sources: [],
      related: [],
      error: null,
    })
    messages.value.push(assistant)

    const payload: ChatStreamRequest = {
      question: question.trim(),
      session_id: sessionId.value,
      course_id: courseId.value,
    }

    try {
      await askStream(
        payload,
        {
          onStatus: ({ label }) => {
            statusLabel.value = label
          },
          onSources: ({ items, session_id }) => {
            sessionId.value = session_id
            assistant.sources = items
          },
          onThinking: ({ content }) => {
            assistant.thinking += content
            statusLabel.value = '正在深度思考…'
          },
          onToken: ({ content }) => {
            // 第一个正文 token 到达 = 思考结束，切换状态文案
            if (assistant.content === '') statusLabel.value = '正在生成回答…'
            assistant.content += content
          },
          onDone: (done: ChatDone) => {
            sessionId.value = done.session_id
            assistant.id = done.message_id
            assistant.sources = done.sources
            assistant.related = done.related_questions
          },
          onError: ({ message }) => {
            assistant.error = message
          },
        },
        controller.signal,
      )
    } catch (err) {
      // 主动中止（点「停止」）是预期行为，不算错误
      const aborted = err instanceof DOMException && err.name === 'AbortError'
      if (!aborted) {
        assistant.error = err instanceof Error ? err.message : '网络异常'
      }
    } finally {
      streaming.value = false
      statusLabel.value = ''
      controller = null
      // 本轮问答已落库（含新建会话），刷新侧栏列表
      void loadSessions()
    }
  }

  /** 停止当前生成（中止 SSE 连接） */
  function stop(): void {
    controller?.abort()
  }

  /** 开新会话：清空本地消息，后端在下次提问时自动建新会话 */
  function newSession(): void {
    if (streaming.value) stop()
    messages.value = []
    sessionId.value = null
  }

  /** 拉取会话列表（进入页面时与每轮问答结束后调用） */
  async function loadSessions(): Promise<void> {
    try {
      sessions.value = await listSessions()
    } catch {
      // 失败时保留旧列表（拦截器已弹提示）
    }
  }

  /** 打开历史会话：从后端装载全部消息，后续提问沿用该 session_id */
  async function openSession(id: number): Promise<void> {
    if (streaming.value) stop()
    try {
      const history = await getSessionMessages(id)
      messages.value = history.map((m) => ({
        id: m.id,
        role: m.role,
        content: m.content,
        thinking: '', // 思考内容不落库，历史消息无思考区块
        sources: m.sources,
        related: [],
        error: null,
      }))
      sessionId.value = id
      // 本地临时 id 从后端最大 id 之后继续，避免与历史消息的 v-for key 冲突
      nextLocalId = history.reduce((acc, m) => Math.max(acc, m.id), 0) + 1
    } catch {
      // 装载失败保持当前界面（拦截器已弹提示）
    }
  }

  /** 删除会话：接口成功后从列表移除；删除的是当前会话时回到空会话 */
  async function removeSession(id: number): Promise<void> {
    try {
      await deleteSession(id)
    } catch {
      return // 删除失败不更新本地列表
    }
    sessions.value = sessions.value.filter((s) => s.id !== id)
    if (sessionId.value === id) newSession()
  }

  /** 退出登录时清空：会话与消息都归属用户，不能留给下一个登录者 */
  function reset(): void {
    if (streaming.value) stop()
    messages.value = []
    sessions.value = []
    sessionId.value = null
    courseId.value = null
    statusLabel.value = ''
  }

  return {
    messages,
    streaming,
    statusLabel,
    sessionId,
    courseId,
    sessions,
    send,
    stop,
    newSession,
    loadSessions,
    openSession,
    removeSession,
    reset,
  }
})
