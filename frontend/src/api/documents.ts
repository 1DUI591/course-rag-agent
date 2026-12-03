/**
 * 课程资料接口：上传 / 列表 / 删除 / 重建索引。
 * 上传立即返回（状态 parsing），解析入库在后台执行，前端轮询列表看状态流转。
 */
import http from './http'

import type { DocumentItem } from '@/types/api'

/** 批量上传资料（multipart；后端整体校验，任一不合格整批拒绝） */
export async function uploadDocuments(courseId: number, files: File[]): Promise<DocumentItem[]> {
  const form = new FormData()
  files.forEach((file) => form.append('files', file))
  // 不手动设置 Content-Type：axios 会自动带上 multipart boundary
  return (await http.post(`/courses/${courseId}/documents`, form)) as DocumentItem[]
}

/** 某课程下的资料列表（最新上传在前） */
export async function listDocuments(courseId: number): Promise<DocumentItem[]> {
  return (await http.get(`/courses/${courseId}/documents`)) as DocumentItem[]
}

/** 删除资料：数据库记录、向量、上传的原始文件一并清理 */
export async function deleteDocument(
  documentId: number,
): Promise<{ document_id: number; deleted_chunks: number }> {
  return (await http.delete(`/documents/${documentId}`)) as {
    document_id: number
    deleted_chunks: number
  }
}

/** 重建索引：重新解析并覆盖向量（调整切块参数后手动触发） */
export async function reindexDocument(documentId: number): Promise<DocumentItem> {
  return (await http.post(`/documents/${documentId}/reindex`)) as DocumentItem
}
