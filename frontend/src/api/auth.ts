/**
 * 认证接口：注册 / 登录 / 退出 / 当前用户。
 * 登录态由后端 HttpOnly Cookie 承载，前端不保存也不读取 token。
 */
import http from './http'

import type { User } from '@/types/api'

/** 注册（成功后后端直接置登录态，免去再登录一次） */
export async function register(payload: {
  username: string
  password: string
  display_name?: string
}): Promise<User> {
  return (await http.post('/auth/register', payload)) as User
}

/** 登录 */
export async function login(payload: { username: string; password: string }): Promise<User> {
  return (await http.post('/auth/login', payload)) as User
}

/** 退出登录（后端清除 Cookie） */
export async function logout(): Promise<void> {
  await http.post('/auth/logout')
}

/**
 * 当前用户；未登录返回 null。
 * 应用启动时调用属于正常流程，因此跳过全局未登录跳转（见 http.ts 的 skipAuthHandler）。
 */
export async function fetchMe(): Promise<User | null> {
  try {
    return (await http.get('/auth/me', { skipAuthHandler: true })) as User
  } catch {
    return null
  }
}
