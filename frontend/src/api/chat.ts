/**
 * 聊天接口封装。
 * 流式问答走 fetch + SSE（见 utils/sse.ts），非流式调试接口走 axios。
 */
import http from './http'
import { openSseStream } from '@/utils/sse'

import type { ChatReply, ChatStreamRequest } from '@/types/api'
import type { StreamHandlers } from '@/utils/sse'

/** 发起一次流式问答（SSE 主链路），事件按到达顺序回调。 */
export function askStream(
  payload: ChatStreamRequest,
  handlers: StreamHandlers,
  signal?: AbortSignal,
): Promise<void> {
  return openSseStream('/api/chat/stream', payload, handlers, signal)
}

/** 非流式问答（调试用）。 */
export async function ask(payload: ChatStreamRequest): Promise<ChatReply> {
  return (await http.post('/chat', payload)) as ChatReply
}
