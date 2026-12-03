import axios from 'axios'
import { ElMessage } from 'element-plus'

import type { ApiResponse } from '@/types/api'

declare module 'axios' {
  export interface AxiosRequestConfig {
    /** 置 true 时，未登录（UNAUTHORIZED）不触发全局跳转与提示，由调用方自行处理 */
    skipAuthHandler?: boolean
  }
}

/**
 * 未登录（含登录过期）时的全局处理，由 main.ts 注入。
 * 不在这里直接 import router / store：会形成
 * http → router → store → api/auth → http 的循环依赖。
 */
let onUnauthorized: (() => void) | null = null

export function setUnauthorizedHandler(handler: () => void): void {
  onUnauthorized = handler
}

/**
 * axios 实例：统一解包后端 { success, data, error } 格式。
 * 调用方 await 得到的直接是 data；失败时统一弹中文提示并 reject。
 */
const http = axios.create({
  baseURL: '/api',
  timeout: 60000,
  // 携带登录 Cookie（HttpOnly，前端读不到但浏览器会自动带上）
  withCredentials: true,
})

http.interceptors.response.use(
  (response) => {
    const body = response.data as ApiResponse
    // 后端约定：success=false 表示业务失败（HTTP 状态码仍为 200）
    if (body && body.success === false) {
      const code = body.error?.code ?? ''
      const message = body.error?.message ?? '请求失败'
      // 未登录 / 登录过期：清状态并回登录页（跳转本身即是反馈，不再叠一个提示）。
      // skipAuthHandler 的请求（如启动时探测 /auth/me）由调用方自行处理，同样不弹提示——
      // 这里必须整体提前 return，否则会落到下面的 ElMessage.error 上，
      // 表现为未登录访客一进站就先看到一条「请先登录」。
      if (code === 'UNAUTHORIZED') {
        if (!response.config.skipAuthHandler) onUnauthorized?.()
        return Promise.reject(new Error(message))
      }
      ElMessage.error(message)
      return Promise.reject(new Error(message))
    }
    // 统一解包：调用方拿到的直接是 data。解包后的类型由调用处自行断言，
    // 这里用 never 绕过 axios 拦截器的返回类型约束（解包是既定契约）。
    return body.data as never
  },
  (error) => {
    const message: string =
      error.response?.data?.error?.message ?? error.message ?? '网络异常，请检查后端服务是否启动'
    ElMessage.error(message)
    return Promise.reject(error)
  },
)

export default http
