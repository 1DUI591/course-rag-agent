/**
 * 课程接口：列表 / 新建。
 * 统一走 axios 拦截器解包，调用方直接拿到 data。
 */
import http from './http'

import type { CourseSummary } from '@/types/api'

/** 课程列表（含资料总数与已索引数） */
export async function listCourses(): Promise<CourseSummary[]> {
  return (await http.get('/courses')) as CourseSummary[]
}

/** 新建课程（名称唯一，重复时后端给出中文提示） */
export async function createCourse(payload: {
  name: string
  description?: string
}): Promise<CourseSummary> {
  return (await http.post('/courses', payload)) as CourseSummary
}
