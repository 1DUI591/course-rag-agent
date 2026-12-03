<script setup lang="ts">
/**
 * 智能问答主界面：左侧历史会话侧栏 + 课程选择 + 消息流 + 输入区。
 * 空会话时展示示例问题（与样例资料对应），点击即可提问，答辩演示友好。
 */
import { onMounted } from 'vue'

import ChatInput from '@/components/chat/ChatInput.vue'
import MessageList from '@/components/chat/MessageList.vue'
import SessionList from '@/components/chat/SessionList.vue'
import { useChatStore } from '@/stores/chat'
import { useCourseStore } from '@/stores/course'

const store = useChatStore()
const courseStore = useCourseStore()

/** 示例问题：与 tests/fixtures/samples.py 生成的样例资料对应 */
const examples = [
  '什么是聚簇索引？',
  '成绩是怎么构成的？',
  '事务有哪四个特性？',
  '实验二要求做什么？',
]

onMounted(() => {
  void courseStore.loadCourses() // 失败不阻塞聊天（拦截器已弹提示）
  void store.loadSessions()
})
</script>

<template>
  <div class="chat-view">
    <SessionList
      :sessions="store.sessions"
      :active-id="store.sessionId"
      @open="store.openSession"
      @remove="store.removeSession"
      @new="store.newSession"
    />

    <div class="chat-main">
      <header class="chat-header">
        <div class="chat-title">
          <h2>智能问答</h2>
          <el-select
            v-model="store.courseId"
            class="course-select"
            size="small"
            placeholder="全部课程"
            clearable
          >
            <el-option v-for="c in courseStore.courses" :key="c.id" :label="c.name" :value="c.id" />
          </el-select>
        </div>
      </header>

      <!-- 空会话：欢迎语 + 示例问题 -->
      <div v-if="store.messages.length === 0" class="welcome">
        <div class="welcome-logo">🎓</div>
        <h3>你好，我是课程答疑助手</h3>
        <p>上传课程资料后，可以问我课程中的任何问题，我会基于资料回答并标注引用来源。</p>
        <div class="examples">
          <button v-for="q in examples" :key="q" class="example-tag" @click="store.send(q)">
            {{ q }}
          </button>
        </div>
      </div>

      <MessageList
        v-else
        :messages="store.messages"
        :streaming="store.streaming"
        @ask="store.send"
      />

      <!-- 流式期间的 Agent 状态提示 -->
      <div v-if="store.streaming" class="status-line">
        <span class="status-dot"></span>{{ store.statusLabel }}
      </div>

      <ChatInput :streaming="store.streaming" @send="store.send" @stop="store.stop" />
    </div>
  </div>
</template>

<style scoped>
.chat-view {
  height: 100%;
  display: flex;
  background: transparent; /* 露出 body 的柔和渐变 */
}

.chat-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
}

.chat-header {
  display: flex;
  align-items: center;
  padding: 12px 28px;
  background: rgba(255, 255, 255, 0.9);
  backdrop-filter: blur(8px);
  border-bottom: 1px solid #eef1f8;
}

.chat-title {
  display: flex;
  align-items: center;
  gap: 16px;
}

.chat-title h2 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.course-select {
  width: 200px;
}

.welcome {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 14px;
  padding: 0 40px;
  text-align: center;
}

.welcome-logo {
  font-size: 44px;
}

.welcome h3 {
  margin: 0;
  font-size: 24px;
  font-weight: 600;
  color: #2b3a55;
}

.welcome p {
  margin: 0;
  color: #8a94a6;
  font-size: 14px;
  max-width: 480px;
  line-height: 1.7;
}

.examples {
  display: flex;
  flex-wrap: wrap;
  justify-content: center;
  gap: 12px;
  margin-top: 16px;
}

/* 示例问题：白色胶囊按钮，悬停上浮 */
.example-tag {
  border: 1px solid #e4e9f5;
  background: #fff;
  color: #4d6bfe;
  font-size: 13px;
  padding: 9px 18px;
  border-radius: 999px;
  cursor: pointer;
  box-shadow: 0 2px 8px rgba(31, 45, 80, 0.05);
  transition: transform 0.15s, box-shadow 0.15s;
}

.example-tag:hover {
  transform: translateY(-2px);
  box-shadow: 0 6px 16px rgba(77, 107, 254, 0.18);
}

/* 状态提示：居中浅蓝胶囊 */
.status-line {
  align-self: center;
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 2px;
  padding: 6px 16px;
  font-size: 12px;
  color: #4d6bfe;
  background: rgba(77, 107, 254, 0.08);
  border-radius: 999px;
}

.status-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #4d6bfe;
  animation: pulse 1.2s ease-in-out infinite;
}

@keyframes pulse {
  0%,
  100% {
    opacity: 1;
  }
  50% {
    opacity: 0.3;
  }
}
</style>
