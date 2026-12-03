/**
 * 课程与资料状态：资料库页与聊天页课程选择器共享。
 *
 * 上传后按 2 秒间隔轮询资料列表，直到没有「解析中」的资料——
 * 后端解析入库在后台任务执行，前端借此看到 parsing → indexed / failed 的流转。
 */
import { defineStore } from 'pinia'
import { ref } from 'vue'

import { createCourse, listCourses } from '@/api/courses'
import { deleteDocument, listDocuments, reindexDocument, uploadDocuments } from '@/api/documents'

import type { CourseSummary, DocumentItem } from '@/types/api'

/** 轮询间隔（毫秒） */
const POLL_INTERVAL = 2000

export const useCourseStore = defineStore('course', () => {
  const courses = ref<CourseSummary[]>([])
  const documents = ref<DocumentItem[]>([])
  const loading = ref(false)

  let timer: number | null = null

  /** 拉取课程列表（失败保留旧列表，拦截器已弹提示） */
  async function loadCourses(): Promise<void> {
    try {
      courses.value = await listCourses()
    } catch {
      /* 忽略 */
    }
  }

  /** 新建课程并刷新列表 */
  async function addCourse(name: string, description = ''): Promise<void> {
    await createCourse({ name, description })
    await loadCourses()
  }

  /** 拉取某课程的资料列表 */
  async function loadDocuments(courseId: number): Promise<void> {
    loading.value = true
    try {
      documents.value = await listDocuments(courseId)
    } catch {
      documents.value = []
    } finally {
      loading.value = false
    }
  }

  /** 是否存在仍在解析中的资料 */
  function hasParsing(): boolean {
    return documents.value.some((doc) => doc.status === 'parsing')
  }

  /** 上传资料：接口返回后立即刷新，并开启轮询直到解析完成 */
  async function upload(courseId: number, files: File[]): Promise<void> {
    await uploadDocuments(courseId, files)
    await loadDocuments(courseId)
    await loadCourses() // 课程卡片上的资料数变了
    startPolling(courseId)
  }

  function startPolling(courseId: number): void {
    stopPolling()
    timer = window.setInterval(async () => {
      await loadDocuments(courseId)
      if (!hasParsing()) stopPolling()
    }, POLL_INTERVAL)
  }

  function stopPolling(): void {
    if (timer !== null) {
      window.clearInterval(timer)
      timer = null
    }
  }

  /** 删除资料（向量与原始文件由后端一并清理） */
  async function removeDocument(documentId: number): Promise<void> {
    await deleteDocument(documentId)
    documents.value = documents.value.filter((doc) => doc.id !== documentId)
    await loadCourses()
  }

  /** 重建索引：状态回 parsing，轮询直到完成 */
  async function rebuildIndex(courseId: number, documentId: number): Promise<void> {
    await reindexDocument(documentId)
    await loadDocuments(courseId)
    startPolling(courseId)
  }

  /** 退出登录时清空课程与资料缓存 */
  function reset(): void {
    stopPolling()
    courses.value = []
    documents.value = []
    loading.value = false
  }

  return {
    courses,
    documents,
    loading,
    loadCourses,
    addCourse,
    loadDocuments,
    upload,
    removeDocument,
    rebuildIndex,
    startPolling,
    stopPolling,
    hasParsing,
    reset,
  }
})
