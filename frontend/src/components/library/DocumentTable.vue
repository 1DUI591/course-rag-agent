<script setup lang="ts">
/**
 * 资料表格：状态流转展示 + 删除 / 重建索引操作。
 * failed 行悬停错误标记可看中文失败原因；删除前二次确认。
 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { computed } from 'vue'

import type { DocumentItem } from '@/types/api'

const props = defineProps<{
  documents: DocumentItem[]
  loading: boolean
}>()

const emit = defineEmits<{
  (e: 'remove', documentId: number): Promise<void>
  (e: 'reindex', documentId: number): Promise<void>
}>()

/** 状态 → 展示文案与标签类型 */
const STATUS_MAP = {
  parsing: { label: '解析中', type: 'warning' },
  indexed: { label: '已索引', type: 'success' },
  failed: { label: '失败', type: 'danger' },
} as const

const TYPE_MAP: Record<string, string> = {
  pdf: 'PDF',
  pptx: 'PPTX',
  docx: 'DOCX',
}

function statusOf(status: string) {
  return STATUS_MAP[status as keyof typeof STATUS_MAP] ?? { label: status, type: 'info' as const }
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / 1024 / 1024).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}

function formatTime(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

/** el-table 插槽的 row 类型是 DefaultRow，模板里统一转回强类型 */
function cast(row: unknown): DocumentItem {
  return row as DocumentItem
}

const hasError = computed(() => (doc: DocumentItem) => doc.status === 'failed' && !!doc.error_message)

async function onRemove(doc: DocumentItem): Promise<void> {
  try {
    await ElMessageBox.confirm(
      `删除「${doc.original_filename}」？向量索引与原始文件将一并清除，删除后问答将检索不到该资料。`,
      '删除资料',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return // 用户取消
  }
  await emit('remove', doc.id)
  ElMessage.success('已删除')
}

async function onReindex(doc: DocumentItem): Promise<void> {
  await emit('reindex', doc.id)
  ElMessage.success(`「${doc.original_filename}」已重新解析，等待索引完成`)
}
</script>

<template>
  <el-table
    v-loading="props.loading"
    :data="props.documents"
    class="document-table"
    empty-text="该课程下还没有资料，上传后即可被问答检索"
  >
    <el-table-column label="文件名" min-width="220">
      <template #default="{ row }">
        <span class="file-name" :title="cast(row).original_filename">
          {{ cast(row).original_filename }}
        </span>
      </template>
    </el-table-column>

    <el-table-column label="类型" width="80">
      <template #default="{ row }">
        <el-tag size="small" effect="plain">
          {{ TYPE_MAP[cast(row).file_type] ?? cast(row).file_type }}
        </el-tag>
      </template>
    </el-table-column>

    <el-table-column label="大小" width="90">
      <template #default="{ row }">{{ formatSize(cast(row).file_size) }}</template>
    </el-table-column>

    <el-table-column label="状态" width="110">
      <template #default="{ row }">
        <el-tooltip
          :disabled="!hasError(cast(row))"
          :content="cast(row).error_message"
          placement="top"
        >
          <el-tag size="small" :type="statusOf(cast(row).status).type">
            {{ statusOf(cast(row).status).label }}
          </el-tag>
        </el-tooltip>
      </template>
    </el-table-column>

    <el-table-column label="切块数" width="90">
      <template #default="{ row }">
        {{ cast(row).status === 'indexed' ? cast(row).chunk_count : '—' }}
      </template>
    </el-table-column>

    <el-table-column label="上传时间" width="150">
      <template #default="{ row }">{{ formatTime(cast(row).created_at) }}</template>
    </el-table-column>

    <el-table-column label="操作" width="150" fixed="right">
      <template #default="{ row }">
        <el-button
          size="small"
          text
          type="primary"
          :disabled="cast(row).status === 'parsing'"
          @click="onReindex(cast(row))"
        >
          重建索引
        </el-button>
        <el-button
          size="small"
          text
          type="danger"
          :disabled="cast(row).status === 'parsing'"
          @click="onRemove(cast(row))"
        >
          删除
        </el-button>
      </template>
    </el-table-column>
  </el-table>
</template>

<style scoped>
.file-name {
  display: inline-block;
  max-width: 100%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  vertical-align: bottom;
}
</style>
