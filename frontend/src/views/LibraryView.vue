<script setup lang="ts">
/**
 * 资料库管理页：课程选择/新建 + 多文件上传 + 资料表格。
 * 上传后 store 自动轮询直到解析完成（parsing → indexed / failed）。
 */
import { ElMessage, ElMessageBox } from 'element-plus'
import { onMounted, onUnmounted, ref, watch } from 'vue'

import DocumentTable from '@/components/library/DocumentTable.vue'
import UploadPanel from '@/components/library/UploadPanel.vue'
import { useCourseStore } from '@/stores/course'

const store = useCourseStore()
/** 资料库页当前选中的课程 id */
const selectedId = ref<number | null>(null)

onMounted(async () => {
  await store.loadCourses()
  // 默认选中第一门课程（有课程时）
  if (store.courses.length > 0) selectedId.value = store.courses[0].id
})

onUnmounted(() => {
  // 离开页面停止轮询，避免空转
  store.stopPolling()
})

watch(selectedId, async (id) => {
  store.stopPolling()
  if (id === null) {
    store.documents = []
    return
  }
  await store.loadDocuments(id)
  // 切换课程时若仍有解析中的资料，继续轮询
  if (store.hasParsing()) store.startPolling(id)
})

/** 新建课程：弹输入框，成功后自动选中 */
async function onCreateCourse(): Promise<void> {
  let name = ''
  try {
    const result = await ElMessageBox.prompt('课程名称（如：数据库系统原理）', '新建课程', {
      confirmButtonText: '创建',
      cancelButtonText: '取消',
      inputPattern: /\S+/,
      inputErrorMessage: '课程名称不能为空',
    })
    name = result.value.trim()
  } catch {
    return // 用户取消
  }
  try {
    await store.addCourse(name)
    const created = store.courses.find((c) => c.name === name)
    if (created) selectedId.value = created.id
    ElMessage.success(`课程「${name}」已创建`)
  } catch {
    /* 拦截器已弹提示（如名称重复） */
  }
}

async function onUpload(files: File[]): Promise<void> {
  if (selectedId.value === null) return
  try {
    await store.upload(selectedId.value, files)
  } catch {
    /* 拦截器已弹提示（格式/大小/课程不存在） */
  }
}
</script>

<template>
  <div class="library-view">
    <header class="library-header">
      <h2>资料库管理</h2>
      <div class="header-actions">
        <el-select
          v-model="selectedId"
          class="course-select"
          placeholder="选择课程"
          clearable
        >
          <el-option v-for="c in store.courses" :key="c.id" :label="c.name" :value="c.id" />
        </el-select>
        <el-button type="primary" plain @click="onCreateCourse">＋ 新建课程</el-button>
      </div>
    </header>

    <main class="library-body">
      <UploadPanel :course-id="selectedId" @upload="onUpload" />

      <el-card class="document-card" shadow="never">
        <template #header>
          <div class="card-header">
            <span>资料列表</span>
            <span v-if="selectedId !== null" class="card-sub">
              共 {{ store.documents.length }} 份 · 已索引
              {{ store.documents.filter((d) => d.status === 'indexed').length }} 份
            </span>
          </div>
        </template>
        <DocumentTable
          :documents="store.documents"
          :loading="store.loading"
          @remove="store.removeDocument"
          @reindex="(id: number) => store.rebuildIndex(selectedId!, id)"
        />
      </el-card>
    </main>
  </div>
</template>

<style scoped>
.library-view {
  height: 100%;
  display: flex;
  flex-direction: column;
  background: #f5f7fa;
  overflow-y: auto;
}

.library-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 24px;
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
}

.library-header h2 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
  color: #303133;
}

.header-actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.course-select {
  width: 240px;
}

.library-body {
  padding: 20px 24px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.document-card :deep(.el-card__header) {
  padding: 12px 16px;
}

.card-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 14px;
  font-weight: 600;
  color: #303133;
}

.card-sub {
  font-size: 12px;
  font-weight: 400;
  color: #909399;
}
</style>
