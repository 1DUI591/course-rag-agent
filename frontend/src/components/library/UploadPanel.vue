<script setup lang="ts">
/**
 * 资料上传面板：拖拽或点击选择多个文件（PDF / PPTX / DOCX），
 * 选中课程后点「开始上传」。上传中禁用按钮，完成后清空文件列表。
 */
import { ElMessage } from 'element-plus'
import { nextTick, ref } from 'vue'

import type { UploadRawFile, UploadUserFile } from 'element-plus'

const props = defineProps<{
  /** 当前选中的课程 id；未选课程时禁用上传 */
  courseId: number | null
}>()

const emit = defineEmits<{
  (e: 'upload', files: File[]): Promise<void>
}>()

const fileList = ref<UploadUserFile[]>([])
const uploading = ref(false)

/** 支持的格式（小写扩展名） */
const FORMAT_RE = /\.(pdf|pptx|docx)$/i

/** 选择文件后立即校验格式：不合法直接移出列表并提示。
 *  注意不能用 before-upload——auto-upload=false 时它在选择阶段不会触发。
 *  移出列表要放 nextTick：change 事件后 v-model 的 update 会把完整列表写回。 */
function onFileChange(_file: unknown, files: UploadUserFile[]): void {
  const bad = files.filter((f) => !FORMAT_RE.test(f.name))
  if (bad.length === 0) return
  ElMessage.warning(
    `「${bad.map((f) => f.name).join('、')}」格式不支持，仅支持 PDF / PPTX / DOCX`,
  )
  const valid = files.filter((f) => FORMAT_RE.test(f.name))
  nextTick(() => {
    fileList.value = valid
  })
}

async function submit(): Promise<void> {
  // UploadRawFile = File & { uid }，兼容 File[] 形参
  const files = fileList.value
    .map((item) => item.raw)
    .filter((raw): raw is UploadRawFile => raw !== undefined)
  if (files.length === 0) return

  uploading.value = true
  try {
    await emit('upload', files)
    fileList.value = []
    ElMessage.success(`已上传 ${files.length} 个文件，正在后台解析索引`)
  } finally {
    uploading.value = false
  }
}
</script>

<template>
  <div class="upload-panel">
    <el-upload
      v-model:file-list="fileList"
      class="upload-area"
      drag
      multiple
      :auto-upload="false"
      accept=".pdf,.pptx,.docx"
      :disabled="uploading"
      @change="onFileChange"
    >
      <div class="upload-tip">
        <div class="upload-icon">📄</div>
        <p>将文件拖到此处，或点击选择（支持多选）</p>
        <p class="upload-formats">支持 PDF / PPTX / DOCX，单个不超过 20MB</p>
      </div>
    </el-upload>

    <div class="upload-actions">
      <el-button
        type="primary"
        :disabled="uploading || !props.courseId || fileList.length === 0"
        :loading="uploading"
        @click="submit"
      >
        {{ uploading ? '上传中…' : `开始上传（已选 ${fileList.length} 个）` }}
      </el-button>
      <span v-if="!props.courseId" class="upload-hint">请先选择或新建课程</span>
    </div>
  </div>
</template>

<style scoped>
.upload-panel {
  display: flex;
  align-items: flex-start;
  gap: 16px;
}

.upload-area {
  flex: 1;
}

.upload-area :deep(.el-upload) {
  width: 100%;
}

.upload-area :deep(.el-upload-dragger) {
  width: 100%;
  padding: 24px 0;
}

.upload-tip {
  color: #606266;
}

.upload-tip p {
  margin: 8px 0 0;
  font-size: 13px;
}

.upload-icon {
  font-size: 28px;
}

.upload-formats {
  color: #909399;
  font-size: 12px;
}

.upload-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding-top: 4px;
  min-width: 180px;
}

.upload-hint {
  font-size: 12px;
  color: #e6a23c;
}
</style>
