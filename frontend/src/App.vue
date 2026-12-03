<script setup lang="ts">
/**
 * 全局布局：左侧导航 + 右侧内容区。
 * el-config-provider 注入中文语言包，让 Element Plus 内置文案（分页、确认框等）显示中文。
 * 登录页（meta.layout === 'blank'）不渲染左侧导航。
 */
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import { ElMessageBox } from 'element-plus'
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

/** 当前高亮菜单项，与路由路径一致 */
const activeMenu = computed(() => route.path)

/** 登录页不渲染左侧导航 */
const showAside = computed(() => route.meta.layout !== 'blank')

/**
 * 菜单按角色过滤。学生只有问答入口；
 * 管理员页面即使手敲 URL 也会被路由守卫拦下，后端接口另有鉴权兜底。
 */
const menus = computed(() =>
  userStore.isAdmin
    ? [
        { path: '/chat', label: '智能问答' },
        { path: '/library', label: '资料库' },
        { path: '/stats', label: '数据统计' },
      ]
    : [{ path: '/chat', label: '智能问答' }],
)

/** 退出登录（二次确认，避免误点） */
async function handleLogout(): Promise<void> {
  try {
    await ElMessageBox.confirm('确定退出登录吗？', '提示', {
      type: 'warning',
      confirmButtonText: '退出',
      cancelButtonText: '取消',
    })
  } catch {
    return // 用户取消
  }
  await userStore.logout()
  void router.replace({ name: 'login' })
}
</script>

<template>
  <el-config-provider :locale="zhCn">
    <el-container class="app-container">
      <!-- 左侧导航栏（登录页不显示） -->
      <el-aside v-if="showAside" width="208px" class="app-aside">
        <div class="app-brand">
          <h1>课程答疑助手</h1>
          <p>基于 RAG-Agent 的课程资料问答</p>
        </div>
        <el-menu :default-active="activeMenu" router class="app-menu">
          <el-menu-item v-for="item in menus" :key="item.path" :index="item.path">
            {{ item.label }}
          </el-menu-item>
        </el-menu>

        <!-- 用户区：显示当前身份与角色，提供退出入口 -->
        <div v-if="userStore.currentUser" class="app-user">
          <div class="app-user-info">
            <span class="app-user-name">{{ userStore.currentUser.display_name }}</span>
            <el-tag :type="userStore.isAdmin ? 'warning' : 'info'" size="small" effect="light">
              {{ userStore.isAdmin ? '管理员' : '学生' }}
            </el-tag>
          </div>
          <el-button link type="primary" size="small" @click="handleLogout">退出登录</el-button>
        </div>
      </el-aside>

      <!-- 右侧内容区 -->
      <el-main class="app-main">
        <router-view />
      </el-main>
    </el-container>
  </el-config-provider>
</template>

<style scoped>
.app-container {
  height: 100%;
}

.app-aside {
  background-color: #ffffff;
  border-right: 1px solid #e4e7ed;
  display: flex;
  flex-direction: column;
}

.app-brand {
  padding: 20px 16px 16px;
  border-bottom: 1px solid #f0f2f5;
}

.app-brand h1 {
  margin: 0;
  font-size: 17px;
  font-weight: 600;
  color: #303133;
}

.app-brand p {
  margin: 6px 0 0;
  font-size: 12px;
  color: #909399;
  line-height: 1.4;
}

.app-menu {
  border-right: none;
  flex: 1;
}

.app-main {
  padding: 0;
  overflow: hidden;
  display: flex;
  flex-direction: column;
}

.app-user {
  padding: 12px 16px;
  border-top: 1px solid #f0f2f5;
}

.app-user-info {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 6px;
}

.app-user-name {
  font-size: 13px;
  font-weight: 500;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
