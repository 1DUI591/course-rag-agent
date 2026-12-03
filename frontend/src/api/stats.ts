/**
 * 数据统计接口：全局总览 + 按课程分组明细。
 */
import http from './http'

import type { StatsData } from '@/types/api'

/** 全局统计（统计页只调这一个接口） */
export async function getStats(): Promise<StatsData> {
  return (await http.get('/stats')) as StatsData
}
