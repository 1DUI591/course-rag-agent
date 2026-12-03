/**
 * 会话管理接口：列表 / 历史消息 / 删除。
 * 统一走 axios 拦截器解包，调用方直接拿到 data。
 */
import http from './http'

import type { SessionMessage, SessionSummary } from '@/types/api'

/** 会话列表（后端按最近活动倒序返回） */
export async function listSessions(): Promise<SessionSummary[]> {
  return (await http.get('/sessions')) as SessionSummary[]
}

/** 某会话的全部历史消息（时间升序） */
export async function getSessionMessages(sessionId: number): Promise<SessionMessage[]> {
  return (await http.get(`/sessions/${sessionId}/messages`)) as SessionMessage[]
}

/** 删除会话（消息一并删除，需前端二次确认） */
export async function deleteSession(sessionId: number): Promise<{ deleted: number }> {
  return (await http.delete(`/sessions/${sessionId}`)) as { deleted: number }
}
