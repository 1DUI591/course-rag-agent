<script setup lang="ts">
/**
 * 登录 / 注册页。
 * 本页 route.meta.layout === 'blank'，App.vue 因此不渲染左侧导航。
 */
import { ElMessage } from 'element-plus'
import { reactive, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { useUserStore } from '@/stores/user'

const route = useRoute()
const router = useRouter()
const userStore = useUserStore()

/** 当前标签页 */
const tab = ref<'login' | 'register'>('login')
const submitting = ref(false)

const form = reactive({
  username: '',
  password: '',
  confirm: '',
  displayName: '',
})

/** 登录/注册成功后回到来源页（被守卫拦下时会带 redirect 参数） */
async function goAfterAuth(): Promise<void> {
  const redirect = route.query.redirect
  await router.replace(typeof redirect === 'string' ? redirect : { name: 'chat' })
}

async function handleSubmit(): Promise<void> {
  if (submitting.value) return

  const username = form.username.trim()
  if (!username || !form.password) {
    ElMessage.warning('请填写用户名和密码')
    return
  }
  if (tab.value === 'register' && form.password !== form.confirm) {
    ElMessage.warning('两次输入的密码不一致')
    return
  }

  submitting.value = true
  try {
    if (tab.value === 'login') {
      await userStore.login(username, form.password)
    } else {
      await userStore.register({
        username,
        password: form.password,
        display_name: form.displayName.trim(),
      })
    }
    ElMessage.success(tab.value === 'login' ? '登录成功' : '注册成功，已自动登录')
    await goAfterAuth()
  } catch {
    // 失败原因由 http 拦截器统一提示
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="login-page">
    <div class="login-card">
      <div class="login-brand">
        <h1>课程答疑助手</h1>
        <p>基于 RAG-Agent 的课程资料问答</p>
      </div>

      <el-tabs v-model="tab" class="login-tabs">
        <el-tab-pane label="登录" name="login" />
        <el-tab-pane label="注册" name="register" />
      </el-tabs>

      <el-form label-position="top" @submit.prevent="handleSubmit">
        <el-form-item label="用户名">
          <el-input
            v-model="form.username"
            placeholder="请输入用户名"
            autocomplete="username"
            @keyup.enter="handleSubmit"
          />
        </el-form-item>

        <el-form-item label="密码">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            :placeholder="tab === 'register' ? '至少 6 位' : '请输入密码'"
            autocomplete="current-password"
            @keyup.enter="handleSubmit"
          />
        </el-form-item>

        <template v-if="tab === 'register'">
          <el-form-item label="确认密码">
            <el-input
              v-model="form.confirm"
              type="password"
              show-password
              placeholder="请再次输入密码"
              @keyup.enter="handleSubmit"
            />
          </el-form-item>
          <el-form-item label="显示名（选填）">
            <el-input v-model="form.displayName" placeholder="留空则使用用户名" />
          </el-form-item>
        </template>

        <el-button
          type="primary"
          class="login-submit"
          :loading="submitting"
          @click="handleSubmit"
        >
          {{ tab === 'login' ? '登录' : '注册并登录' }}
        </el-button>
      </el-form>

      <p class="login-hint">
        学生账号可自行注册；管理员账号由系统预置，不开放注册。
      </p>
    </div>
  </div>
</template>

<style scoped>
.login-page {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 24px;
  overflow: auto;
}

.login-card {
  width: 100%;
  max-width: 380px;
  padding: 32px 28px 24px;
  background: #fff;
  border-radius: 16px;
  box-shadow: 0 7px 32px rgba(77, 107, 254, 0.12);
}

.login-brand {
  text-align: center;
  margin-bottom: 8px;
}

.login-brand h1 {
  margin: 0;
  font-size: 20px;
  font-weight: 600;
  color: #1f2329;
}

.login-brand p {
  margin: 6px 0 0;
  font-size: 13px;
  color: #8a8f99;
}

.login-tabs {
  margin-top: 12px;
}

.login-submit {
  width: 100%;
  margin-top: 4px;
}

.login-hint {
  margin: 18px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: #8a8f99;
  text-align: center;
}
</style>
