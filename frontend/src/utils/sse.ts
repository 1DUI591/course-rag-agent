/**
 * SSE 流读取器：fetch + ReadableStream 手写解析后端事件流。
 *
 * EventSource 不支持 POST 请求体，因此问答流必须用 fetch 自读：
 * 按空行切事件块，块内解析 event:/data: 前缀。
 * TextDecoder 用流模式解码，中文字符跨 chunk 边界也不会乱码。
 */

import type { SourceItem } from '@/types/api'

/** 各类事件的处理回调（按需传入） */
export interface StreamHandlers {
  onStatus?: (payload: { label: string }) => void
  onSources?: (payload: { items: SourceItem[]; session_id: number }) => void
  /** 模型推理过程增量（思考模式开启时，先于正文 token） */
  onThinking?: (payload: { content: string }) => void
  onToken?: (payload: { content: string }) => void
  onDone?: (payload: ChatDone) => void
  onError?: (payload: { code: string; message: string }) => void
}

/** done 事件数据（与后端 SSE 协议一致） */
export interface ChatDone {
  session_id: number
  message_id: number
  sources: SourceItem[]
  related_questions: string[]
}

/**
 * 发起一次 SSE 流式请求，事件按到达顺序回调。
 * 传入 AbortSignal 可中止（停止生成）；正常结束或中止后 Promise 才 resolve。
 */
export async function openSseStream(
  url: string,
  body: unknown,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
    // 后端按 Cookie 判断登录态，不带凭证会被直接拒绝
    credentials: 'include',
  })

  // 后端业务错误（未登录、参数错误等）返回的是统一 JSON 而不是事件流。
  // 必须在这里识别：否则解析器找不到 event:/data: 行，调用方什么提示都收不到，
  // 表现为「点了发送没反应」。
  const contentType = response.headers.get('content-type') ?? ''
  if (contentType.includes('application/json')) {
    const payload = (await response.json().catch(() => null)) as {
      error?: { code?: string; message?: string }
      detail?: string
    } | null
    handlers.onError?.({
      code: payload?.error?.code ?? 'HTTP_ERROR',
      message: payload?.error?.message ?? payload?.detail ?? `请求失败（HTTP ${response.status}）`,
    })
    return
  }

  if (!response.ok || !response.body) {
    handlers.onError?.({ code: 'HTTP_ERROR', message: `请求失败（HTTP ${response.status}）` })
    return
  }

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''

  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) break
      buffer += decoder.decode(value, { stream: true })

      // 按空行切出完整事件块；最后一个不完整的块留在 buffer 等下一轮
      let boundary = buffer.indexOf('\n\n')
      while (boundary !== -1) {
        const block = buffer.slice(0, boundary)
        buffer = buffer.slice(boundary + 2)
        dispatch(block, handlers)
        boundary = buffer.indexOf('\n\n')
      }
    }
    // 流结束时处理残留块（后端每条事件都以空行结尾，正常情况为空）
    if (buffer.trim()) dispatch(buffer, handlers)
  } finally {
    reader.releaseLock()
  }
}

/** 解析一个事件块并分发到对应回调 */
function dispatch(block: string, handlers: StreamHandlers): void {
  let event = 'message'
  const dataLines: string[] = []

  for (const line of block.split('\n')) {
    if (line.startsWith('event:')) event = line.slice(6).trim()
    else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
  }
  if (dataLines.length === 0) return

  const raw = dataLines.join('\n')
  let payload: Record<string, unknown>
  try {
    payload = JSON.parse(raw) as Record<string, unknown>
  } catch {
    payload = { content: raw } // 兜底：非 JSON 的 data 按纯文本 token 处理
  }

  switch (event) {
    case 'status':
      handlers.onStatus?.(payload as unknown as { label: string })
      break
    case 'sources':
      handlers.onSources?.(payload as unknown as { items: SourceItem[]; session_id: number })
      break
    case 'thinking':
      handlers.onThinking?.(payload as unknown as { content: string })
      break
    case 'token':
      handlers.onToken?.(payload as unknown as { content: string })
      break
    case 'done':
      handlers.onDone?.(payload as unknown as ChatDone)
      break
    case 'error':
      handlers.onError?.(payload as unknown as { code: string; message: string })
      break
    default:
      break
  }
}
