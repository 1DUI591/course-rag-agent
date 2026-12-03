<script setup lang="ts">
/**
 * 数据统计页：业务总览数字卡片 + 按课程分组表格 + 后端服务状态卡。
 * 答辩时可配合讲「知识库规模与使用情况」。
 */
import { onMounted, ref } from 'vue'

import http from '@/api/http'
import { getStats } from '@/api/stats'

import type { HealthInfo, StatsData } from '@/types/api'

const health = ref<HealthInfo | null>(null)
const healthFailed = ref(false)

const stats = ref<StatsData | null>(null)
const statsLoading = ref(false)

async function loadHealth(): Promise<void> {
  healthFailed.value = false
  try {
    health.value = await http.get<never, HealthInfo>('/health')
  } catch {
    healthFailed.value = true
    health.value = null
  }
}

async function loadStats(): Promise<void> {
  statsLoading.value = true
  try {
    stats.value = await getStats()
  } catch {
    stats.value = null // 拦截器已弹提示
  } finally {
    statsLoading.value = false
  }
}

/** 总览卡片定义：标题 + 数据字段 */
const CARDS: { title: string; field: keyof StatsData['overview'] }[] = [
  { title: '课程数', field: 'course_count' },
  { title: '资料总数', field: 'document_count' },
  { title: '已索引', field: 'indexed_document_count' },
  { title: '索引失败', field: 'failed_document_count' },
  { title: '切块总数', field: 'chunk_count' },
  { title: '会话数', field: 'session_count' },
  { title: '消息数', field: 'message_count' },
]

onMounted(() => {
  void loadHealth()
  void loadStats()
})
</script>

<template>
  <div class="stats-view">
    <header class="stats-header">
      <h2>数据统计</h2>
      <el-button size="small" @click="loadStats">刷新</el-button>
    </header>

    <main class="stats-body">
      <!-- 业务总览 -->
      <section v-loading="statsLoading">
        <div v-if="stats" class="cards">
          <el-card v-for="card in CARDS" :key="card.field" class="stat-card" shadow="never">
            <div class="stat-value">{{ stats.overview[card.field] }}</div>
            <div class="stat-title">{{ card.title }}</div>
          </el-card>
        </div>
        <el-empty v-else-if="!statsLoading" description="暂无统计数据" />
      </section>

      <!-- 按课程分组 -->
      <el-card v-if="stats && stats.per_course.length > 0" class="course-card" shadow="never">
        <template #header>
          <span class="card-title">按课程分组</span>
        </template>
        <el-table :data="stats.per_course" empty-text="暂无课程数据">
          <el-table-column prop="name" label="课程" min-width="180" />
          <el-table-column prop="document_count" label="资料数" width="100" />
          <el-table-column prop="indexed_count" label="已索引" width="100" />
          <el-table-column prop="chunk_count" label="切块数" width="100" />
        </el-table>
      </el-card>

      <!-- 后端服务状态（P0 保留，验证配置用） -->
      <el-card class="course-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span class="card-title">后端服务状态</span>
            <el-button size="small" text @click="loadHealth">重新检测</el-button>
          </div>
        </template>

        <el-alert
          v-if="healthFailed"
          type="error"
          :closable="false"
          title="无法连接后端服务"
          description="请确认后端已启动：在 backend 目录运行 uvicorn app.main:app --port 8000"
        />

        <el-descriptions v-else-if="health" :column="2" border>
          <el-descriptions-item label="服务状态">
            <el-tag type="success">{{ health.status }}</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="对话模型密钥">
            <el-tag v-if="health.api_key_configured" type="success">已配置</el-tag>
            <el-tag v-else type="warning">未配置</el-tag>
          </el-descriptions-item>
          <el-descriptions-item label="对话模型">{{ health.chat_model }}</el-descriptions-item>
          <el-descriptions-item label="向量模型">{{ health.embedding_model }}</el-descriptions-item>
        </el-descriptions>
      </el-card>
    </main>
  </div>
</template>

<style scoped>
.stats-view {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #f5f7fa;
  overflow-y: auto;
}

.stats-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 24px;
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
}

.stats-header h2 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.stats-body {
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.cards {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 12px;
}

.stat-card {
  text-align: center;
}

.stat-value {
  font-size: 26px;
  font-weight: 600;
  color: #409eff;
  line-height: 1.2;
}

.stat-title {
  margin-top: 6px;
  font-size: 12px;
  color: #909399;
}

.card-title {
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
</style>
