/**
 * 登录状态：当前用户与角色。
 *
 * token 存在 HttpOnly Cookie 里，前端只保留用户信息用于界面展示与路由放行；
 * 真正的权限判定在后端，这里只负责体验（隐藏入口、提前跳转）。
 */
import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import * as authApi from '@/api/auth'
import { useChatStore } from '@/stores/chat'
import { useCourseStore } from '@/stores/course'

import type { User } from '@/types/api'

export const useUserStore = defineStore('user', () => {
  const currentUser = ref<User | null>(null)
  /** 是否已完成首次登录态探测，避免每次路由跳转都请求 /auth/me */
  const initialized = ref(false)

  const isLoggedIn = computed(() => currentUser.value !== null)
  const isAdmin = computed(() => currentUser.value?.role === 'admin')

  /** 首次进入应用时恢复登录态；之后走缓存 */
  async function ensureInitialized(): Promise<void> {
    if (initialized.value) return
    currentUser.value = await authApi.fetchMe()
    initialized.value = true
  }

  async function login(username: string, password: string): Promise<void> {
    currentUser.value = await authApi.login({ username, password })
    initialized.value = true
  }

  async function register(payload: {
    username: string
    password: string
    display_name?: string
  }): Promise<void> {
    currentUser.value = await authApi.register(payload)
    initialized.value = true
  }

  async function logout(): Promise<void> {
    try {
      await authApi.logout()
    } finally {
      // 接口失败也要清本地状态，否则界面停在「已登录」但请求全部被拒
      clear()
    }
  }

  /** 清空登录态与依赖用户身份的页面数据（登出、登录过期时调用） */
  function clear(): void {
    currentUser.value = null
    initialized.value = true // 已探测过：结论是未登录
    useChatStore().reset()
    useCourseStore().reset()
  }

  return {
    currentUser,
    initialized,
    isLoggedIn,
    isAdmin,
    ensureInitialized,
    login,
    register,
    logout,
    clear,
  }
})
