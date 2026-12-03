<script setup lang="ts">
/**
 * 引用来源卡片：文件名 + 位置 + 相似度 + 片段摘要。
 * 编号 [1] 与回答正文中的引用标注一一对应（点击卡片无跳转，仅作凭证展示）。
 */
import { computed } from 'vue'

import type { SourceItem } from '@/types/api'

const props = defineProps<{ source: SourceItem }>()

/** 相似度转百分比（0.6591 → 66%） */
const scorePercent = computed(() => `${Math.round(props.source.score * 100)}%`)
</script>

<template>
  <div class="source-card">
    <div class="source-head">
      <span class="source-index">[{{ source.index }}]</span>
      <span class="source-file" :title="source.filename">{{ source.filename }}</span>
      <span class="source-location">{{ source.location_label }}</span>
      <span v-if="source.section" class="source-section">{{ source.section }}</span>
      <span class="source-score">{{ scorePercent }}</span>
    </div>
    <p class="source-snippet">{{ source.snippet }}</p>
  </div>
</template>

<style scoped>
.source-card {
  border: 1px solid #e8ecf5;
  border-radius: 10px;
  padding: 8px 12px;
  background: #f8faff;
  font-size: 12px;
}

.source-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.source-index {
  color: #409eff;
  font-weight: 600;
}

.source-file {
  color: #303133;
  font-weight: 500;
  max-width: 180px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.source-location,
.source-section {
  color: #909399;
}

.source-score {
  margin-left: auto;
  color: #67c23a;
}

.source-snippet {
  margin: 6px 0 0;
  color: #606266;
  line-height: 1.6;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
</style>
