<script setup lang="ts">
/**
 * 会话侧栏：新会话入口 + 历史会话列表。
 * 点击切换会话（父级负责从后端装载历史消息）；删除前二次确认。
 */
import { ElMessageBox } from 'element-plus'

import type { SessionSummary } from '@/types/api'

const props = defineProps<{
  sessions: SessionSummary[]
  /** 当前会话 id，用于高亮 */
  activeId: number | null
}>()

const emit = defineEmits<{
  (e: 'open', id: number): void
  (e: 'remove', id: number): void
  (e: 'new'): void
}>()

/** 最近活动时间 → 简洁文案：今天只显时分，更早显月日 */
function formatTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  const now = new Date()
  if (date.toDateString() === now.toDateString()) {
    const pad = (n: number) => String(n).padStart(2, '0')
    return `${pad(date.getHours())}:${pad(date.getMinutes())}`
  }
  return `${date.getMonth() + 1}月${date.getDate()}日`
}

async function onRemove(id: number): Promise<void> {
  try {
    await ElMessageBox.confirm('删除后无法恢复，确定删除该会话？', '删除会话', {
      type: 'warning',
      confirmButtonText: '删除',
      cancelButtonText: '取消',
    })
  } catch {
    return // 用户取消
  }
  emit('remove', id)
}
</script>

<template>
  <aside class="session-side">
    <div class="session-head">
      <span class="session-title">历史会话</span>
      <el-button size="small" type="primary" text @click="emit('new')">＋ 新会话</el-button>
    </div>

    <div class="session-list">
      <div
        v-for="s in props.sessions"
        :key="s.id"
        class="session-item"
        :class="{ active: s.id === props.activeId }"
        @click="emit('open', s.id)"
      >
        <div class="session-info">
          <div class="session-name" :title="s.title">{{ s.title }}</div>
          <div class="session-meta">
            {{ s.message_count }} 条消息 · {{ formatTime(s.last_active_at) }}
          </div>
        </div>
        <span class="session-del" title="删除会话" @click.stop="onRemove(s.id)">✕</span>
      </div>
      <div v-if="props.sessions.length === 0" class="session-empty">暂无会话记录</div>
    </div>
  </aside>
</template>

<style scoped>
.session-side {
  width: 220px;
  flex-shrink: 0;
  background: rgba(255, 255, 255, 0.85);
  backdrop-filter: blur(8px);
  border-right: 1px solid #eef1f8;
  display: flex;
  flex-direction: column;
}

.session-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 14px;
  border-bottom: 1px solid #f0f2f5;
}

.session-title {
  font-size: 13px;
  font-weight: 600;
  color: #606266;
}

.session-list {
  flex: 1;
  overflow-y: auto;
  padding: 8px;
}

.session-item {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 8px 10px;
  border-radius: 10px;
  cursor: pointer;
  transition: background 0.15s;
}

.session-item:hover {
  background: #f4f7fd;
}

.session-item.active {
  background: #eef2ff;
}

.session-info {
  flex: 1;
  min-width: 0;
}

.session-name {
  font-size: 13px;
  color: #303133;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.session-item.active .session-name {
  color: #4d6bfe;
}

.session-meta {
  font-size: 11px;
  color: #909399;
  margin-top: 2px;
}

.session-del {
  display: none;
  font-size: 12px;
  color: #c0c4cc;
  padding: 2px 4px;
  border-radius: 4px;
}

.session-item:hover .session-del {
  display: inline;
}

.session-del:hover {
  color: #f56c6c;
  background: #fef0f0;
}

.session-empty {
  padding: 24px 0;
  text-align: center;
  font-size: 12px;
  color: #c0c4cc;
}
</style>
