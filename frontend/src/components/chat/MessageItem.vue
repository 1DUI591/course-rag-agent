<script setup lang="ts">
/**
 * 单条消息：用户气泡居右（渐变蓝），助手消息带 Markdown 渲染、引用来源卡片
 * 与相似问题推荐。思考模式开启时，正文上方显示可折叠的推理过程区块
 * （类似 DeepSeek 官方聊天：生成时自动展开，完成后收起，点击可再展开）。
 * 流式期间只渲染已完成段落，正在生成的段落显示纯文本（防 markdown 半成品闪烁）。
 */
import { computed, ref, watch } from 'vue'

import SourceCard from './SourceCard.vue'
import { renderMarkdown, renderStreamingMarkdown } from '@/utils/markdown'

import type { ChatMessage } from '@/stores/chat'

const props = defineProps<{
  message: ChatMessage
  streaming: boolean
}>()

const emit = defineEmits<{ (e: 'ask', question: string): void }>()

const html = computed(() =>
  props.streaming && props.message.role === 'assistant'
    ? renderStreamingMarkdown(props.message.content)
    : renderMarkdown(props.message.content),
)

/** 相似问题推荐只在生成结束后展示，避免流式期间点击引发并发请求 */
const showRelated = computed(() => !props.streaming && props.message.related.length > 0)

/** 思考区块展开状态：生成中自动展开，完成后收起 */
const thinkingOpen = ref(true)
watch(
  () => props.streaming,
  (streaming) => {
    if (!streaming) thinkingOpen.value = false
  },
)

const thinkingLabel = computed(() =>
  props.streaming ? '正在深度思考…' : '已深度思考',
)
</script>

<template>
  <div class="message" :class="message.role">
    <div class="avatar">{{ message.role === 'user' ? '我' : '助' }}</div>
    <div class="body">
      <!-- 思考过程：可折叠，灰色小字，不参与 markdown 渲染 -->
      <div v-if="message.role === 'assistant' && message.thinking" class="thinking">
        <div class="thinking-head" @click="thinkingOpen = !thinkingOpen">
          <span class="thinking-arrow">{{ thinkingOpen ? '▾' : '▸' }}</span>
          <span class="thinking-label">{{ thinkingLabel }}</span>
        </div>
        <div v-if="thinkingOpen" class="thinking-body">{{ message.thinking }}</div>
      </div>

      <div class="content md-body" v-html="html"></div>
      <div v-if="message.error" class="error-banner">回答失败：{{ message.error }}</div>
      <div v-if="message.sources.length" class="sources">
        <SourceCard v-for="s in message.sources" :key="s.index" :source="s" />
      </div>
      <div v-if="showRelated" class="related">
        <span class="related-label">继续追问：</span>
        <el-tag
          v-for="q in message.related"
          :key="q"
          class="related-tag"
          effect="plain"
          @click="emit('ask', q)"
        >
          {{ q }}
        </el-tag>
      </div>
    </div>
  </div>
</template>

<style scoped>
.message {
  display: flex;
  gap: 10px;
  margin-bottom: 22px;
  animation: fade-in 0.25s ease;
}

.message.user {
  flex-direction: row-reverse;
}

.avatar {
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  color: #fff;
}

.message.assistant .avatar {
  background: linear-gradient(135deg, #4d6bfe, #6b8afd);
}

.message.user .avatar {
  background: #c0c4cc;
}

.body {
  max-width: 76%;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

/* 用户气泡：渐变蓝、右侧小圆角（像对话尾巴） */
.message.user .body {
  background: linear-gradient(135deg, #4d6bfe, #6b8afd);
  color: #fff;
  border-radius: 16px 4px 16px 16px;
  padding: 10px 16px;
  max-width: 60%;
  box-shadow: 0 2px 10px rgba(77, 107, 254, 0.25);
}

/* 助手卡片：白底大圆角 + 柔和阴影 */
.message.assistant .body {
  background: #fff;
  border-radius: 4px 16px 16px 16px;
  padding: 12px 16px;
  box-shadow: 0 2px 12px rgba(31, 45, 80, 0.06);
}

/* 思考区块：灰字、左侧细边，生成时自动展开，点击头部切换 */
.thinking {
  border-left: 2px solid #e0e4ee;
  padding: 2px 0 2px 10px;
}

.thinking-head {
  display: flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
  user-select: none;
  color: #9aa3b2;
  font-size: 12px;
  line-height: 1.6;
}

.thinking-head:hover {
  color: #6b7a90;
}

.thinking-arrow {
  font-size: 10px;
}

.thinking-body {
  margin-top: 6px;
  color: #9aa3b2;
  font-size: 12.5px;
  line-height: 1.7;
  white-space: pre-wrap;
  word-break: break-word;
}

.error-banner {
  color: #f56c6c;
  font-size: 13px;
  border: 1px dashed #f56c6c;
  border-radius: 8px;
  padding: 6px 10px;
}

.sources {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.related {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 8px;
  border-top: 1px dashed #e4e7ed;
}

.related-label {
  font-size: 12px;
  color: #909399;
}

.related-tag {
  cursor: pointer;
  border-radius: 999px;
}

@keyframes fade-in {
  from {
    opacity: 0;
    transform: translateY(6px);
  }
  to {
    opacity: 1;
    transform: translateY(0);
  }
}
</style>
