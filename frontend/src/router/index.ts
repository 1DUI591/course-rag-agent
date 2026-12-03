import { ElMessage } from 'element-plus'
import { createRouter, createWebHistory } from 'vue-router'

import { useUserStore } from '@/stores/user'

declare module 'vue-router' {
  interface RouteMeta {
    /** 浏览器标签标题 */
    title?: string
    /** 无需登录即可访问（仅登录页） */
    public?: boolean
    /** 仅管理员可访问 */
    requiresAdmin?: boolean
    /** 'blank' 时不渲染左侧导航 */
    layout?: 'blank'
  }
}

/**
 * 路由配置：智能问答为默认页。
 * 页面组件懒加载，首屏只加载当前页代码。
 */
const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', redirect: '/chat' },
    {
      path: '/login',
      name: 'login',
      component: () => import('@/views/LoginView.vue'),
      meta: { title: '登录', public: true, layout: 'blank' },
    },
    {
      path: '/chat',
      name: 'chat',
      component: () => import('@/views/ChatView.vue'),
      meta: { title: '智能问答' },
    },
    {
      path: '/library',
      name: 'library',
      component: () => import('@/views/LibraryView.vue'),
      meta: { title: '资料库', requiresAdmin: true },
    },
    {
      path: '/stats',
      name: 'stats',
      component: () => import('@/views/StatsView.vue'),
      meta: { title: '数据统计', requiresAdmin: true },
    },
  ],
})

/**
 * 路由守卫：首次导航时探测一次登录态，之后走 store 缓存。
 * 注意这里的放行只是体验优化——真正的权限判定在后端，前端的守卫可被绕过。
 */
router.beforeEach(async (to) => {
  const userStore = useUserStore()
  await userStore.ensureInitialized()

  if (to.meta.public) {
    // 已登录还去登录页：直接回问答页
    return userStore.isLoggedIn ? { name: 'chat' } : true
  }
  if (!userStore.isLoggedIn) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }
  if (to.meta.requiresAdmin && !userStore.isAdmin) {
    ElMessage.warning('该页面需要管理员权限')
    return { name: 'chat' }
  }
  return true
})

// 同步页面标题，便于浏览器标签辨识
router.afterEach((to) => {
  document.title = to.meta.title ? `${to.meta.title} - 课程答疑助手` : '课程答疑助手'
})

export default router
