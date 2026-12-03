<script setup lang="ts">
/**
 * 消息列表：流式更新时若用户停留在底部附近则自动跟随滚动。
 * 用户向上翻历史时不打扰（只在底部附近才滚）。
 */
import { nextTick, ref, watch } from 'vue'

import MessageItem from './MessageItem.vue'

import type { ChatMessage } from '@/stores/chat'

const props = defineProps<{
  messages: ChatMessage[]
  streaming: boolean
}>()

const emit = defineEmits<{ (e: 'ask', question: string): void }>()

const listRef = ref<HTMLElement | null>(null)

/** 是否在底部附近（阈值 80px） */
function nearBottom(): boolean {
  const el = listRef.value
  if (!el) return true
  return el.scrollHeight - el.scrollTop - el.clientHeight < 80
}

// 消息内容长度变化（含流式增量）都会触发；新消息插入也改变 join 结果
watch(
  () => props.messages.map((m) => m.content.length).join(','),
  async () => {
    if (!nearBottom()) return
    await nextTick()
    listRef.value?.scrollTo({ top: listRef.value.scrollHeight })
  },
)
</script>

<template>
  <div ref="listRef" class="message-list">
    <MessageItem
      v-for="message in messages"
      :key="message.id"
      :message="message"
      :streaming="streaming"
      @ask="emit('ask', $event)"
    />
  </div>
</template>

<style scoped>
.message-list {
  flex: 1;
  overflow-y: auto;
  padding: 24px 28px;
  background: transparent;
}
</style>
