import { createPinia } from 'pinia'
import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import './style.css'
// 代码高亮主题（回答中的代码块，如 SQL 示例）
import 'highlight.js/styles/github.css'
// 脚本中手动 import 的 Element Plus 服务（ElMessage / ElMessageBox）
// 不经过自动导入的样式解析，必须手动引入主题样式，否则弹窗/提示无样式
import 'element-plus/theme-chalk/el-message.css'
import 'element-plus/theme-chalk/el-message-box.css'
import 'element-plus/theme-chalk/el-overlay.css'
import 'element-plus/theme-chalk/el-input.css'

import { setUnauthorizedHandler } from '@/api/http'
import { useUserStore } from '@/stores/user'

const app = createApp(App)
const pinia = createPinia()

app.use(pinia)
app.use(router)

// 登录过期时清状态并回登录页。注册在这里而不是 http.ts 里直接 import，
// 是为了避开 http → router → store → api/auth → http 的循环依赖。
setUnauthorizedHandler(() => {
  useUserStore().clear()
  void router.replace({ name: 'login' })
})

app.mount('#app')
