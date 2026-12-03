<script setup lang="ts">
/**
 * 问题输入框（DeepSeek 官方风格：居中悬浮的圆角胶囊）：
 * Enter 发送，Shift+Enter 换行；流式期间禁用输入、圆形按钮变为「停止」。
 */
import { ref } from 'vue'

const props = defineProps<{ streaming: boolean }>()

const emit = defineEmits<{
  (e: 'send', question: string): void
  (e: 'stop'): void
}>()

const text = ref('')

function submit(): void {
  const question = text.value.trim()
  if (!question || props.streaming) return
  emit('send', question)
  text.value = ''
}
</script>

<template>
  <div class="chat-input">
    <div class="input-pill" :class="{ streaming }">
      <el-input
        v-model="text"
        type="textarea"
        :rows="1"
        :autosize="{ minRows: 1, maxRows: 6 }"
        resize="none"
        :placeholder="
          streaming ? '正在生成回答…' : '输入课程相关的问题，Enter 发送，Shift+Enter 换行'
        "
        :disabled="streaming"
        @keydown.enter.exact.prevent="submit"
      />
      <button
        v-if="streaming"
        class="send-btn stop"
        title="停止生成"
        @click="emit('stop')"
      >
        <span class="stop-icon"></span>
      </button>
      <button
        v-else
        class="send-btn"
        :disabled="!text.trim()"
        title="发送"
        @click="submit"
      >
        ↑
      </button>
    </div>
    <p class="input-tip">回答基于课程资料生成，可点击引用来源核对原文</p>
  </div>
</template>

<style scoped>
.chat-input {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding: 14px 24px 18px;
  background: transparent;
}

/* 胶囊容器：白底、大圆角、柔和阴影，聚焦时描边 */
.input-pill {
  width: 100%;
  max-width: 820px;
  background: #fff;
  border-radius: 24px;
  border: 1px solid #e8ecf5;
  box-shadow: 0 4px 20px rgba(31, 45, 80, 0.08);
  padding: 10px 14px 10px 20px;
  display: flex;
  align-items: flex-end;
  gap: 10px;
  transition: border-color 0.2s, box-shadow 0.2s;
}

.input-pill:focus-within {
  border-color: #4d6bfe;
  box-shadow: 0 4px 20px rgba(77, 107, 254, 0.15);
}

.input-pill.streaming {
  opacity: 0.85;
}

.input-pill :deep(.el-textarea__inner) {
  border: none;
  box-shadow: none;
  background: transparent;
  padding: 4px 0;
  font-size: 14px;
  line-height: 1.6;
  resize: none;
}

/* 圆形发送按钮：渐变蓝 + 白色箭头 */
.send-btn {
  flex-shrink: 0;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  border: none;
  background: linear-gradient(135deg, #4d6bfe, #6b8afd);
  color: #fff;
  font-size: 17px;
  line-height: 1;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  transition: opacity 0.2s, transform 0.15s;
}

.send-btn:hover:not(:disabled) {
  transform: translateY(-1px);
}

.send-btn:disabled {
  background: #d8deee;
  cursor: not-allowed;
}

.send-btn.stop {
  background: #f56c6c;
}

.stop-icon {
  width: 12px;
  height: 12px;
  border-radius: 3px;
  background: #fff;
}

.input-tip {
  margin: 0;
  font-size: 12px;
  color: #b3bac6;
}
</style>
