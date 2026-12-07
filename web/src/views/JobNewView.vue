<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppPage from '@/components/base/AppPage.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import ConvertOptionsForm from '@/components/business/ConvertOptionsForm.vue'
import FileSummary from '@/components/business/FileSummary.vue'
import UploadDropzone from '@/components/business/UploadDropzone.vue'
import { errorMessage } from '@/api/client'
import { createJob } from '@/api/jobs'
import type { UploadSession } from '@/api/types'
import { createUpload, deleteUpload } from '@/api/uploads'
import { engineIssue } from '@/composables/useEngine'
import { useConvertForm } from '@/composables/useConvertForm'
import { useSystemStore } from '@/stores/system'
import { useToastStore } from '@/stores/toast'

const router = useRouter()
const system = useSystemStore()
const toast = useToastStore()

const session = ref<UploadSession | null>(null)
const uploading = ref(false)
const uploadError = ref<string | null>(null)

const form = useConvertForm(() => system.capabilities, () => system.settings)
const submitting = ref(false)
const submitError = ref<string | null>(null)

const file = computed(() => session.value?.files[0] ?? null)
const issue = computed(() => {
  if (!file.value) {
    return null
  }
  if (file.value.encrypted) {
    return '该文件已加密，暂不支持转换'
  }
  return engineIssue(form.value.options.engine, system.capabilities, form.value.options.allow_remote)
})
const canSubmit = computed(() => Boolean(session.value) && !issue.value && !submitting.value)

onMounted(() => {
  if (!system.capabilities || !system.settings) {
    void system.load()
  }
})

async function onFiles(files: File[]): Promise<void> {
  if (!files.length) {
    return
  }
  uploading.value = true
  uploadError.value = null
  try {
    session.value = await createUpload(files.slice(0, 1))
    toast.success('文件已上传')
  } catch (error) {
    uploadError.value = errorMessage(error)
    toast.error(uploadError.value)
  } finally {
    uploading.value = false
  }
}

async function resetFile(): Promise<void> {
  if (session.value) {
    try {
      await deleteUpload(session.value.id)
    } catch {
      // 会话会在 TTL 后自动清理，这里忽略删除失败。
    }
  }
  session.value = null
  uploadError.value = null
  submitError.value = null
}

async function submit(): Promise<void> {
  if (!canSubmit.value || !session.value || !file.value) {
    return
  }
  submitting.value = true
  submitError.value = null
  try {
    const job = await createJob({
      upload_id: session.value.id,
      file_index: 0,
      options: form.value.options,
      metadata: form.value.metadata,
    })
    toast.success('转换任务已创建')
    await router.push(`/jobs/${job.id}`)
  } catch (error) {
    submitError.value = errorMessage(error)
    toast.error(submitError.value)
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <AppPage
    title="新建转换"
    description="上传一份 PDF，确认参数后创建转换任务。"
    :breadcrumbs="[{ label: '任务', to: '/jobs' }, { label: '新建转换' }]"
  >
    <template #actions>
      <v-btn variant="text" to="/jobs">返回任务列表</v-btn>
    </template>

    <section v-if="!session" class="new-job__upload">
      <div>
        <h2 class="new-job__upload-title">选择 PDF</h2>
        <p class="new-job__upload-desc">单文件转换，上传后解析页数与加密状态</p>
      </div>
      <UploadDropzone
        :multiple="false"
        :disabled="uploading"
        hint="支持 PDF，单文件不超过 500MB"
        @files="onFiles"
        @error="toast.show($event, 'info')"
      />
      <p v-if="uploading" class="new-job__state" aria-live="polite">正在上传并解析 PDF…</p>
      <p v-if="uploadError" class="new-job__error" role="alert">{{ uploadError }}</p>
    </section>

    <template v-else>
      <div class="new-job__grid">
        <AppPanel title="文件" dense>
          <FileSummary :files="session.files" :selected-index="0" />
          <div class="new-job__file-actions">
            <v-btn variant="text" size="small" :disabled="uploading" @click="resetFile">
              重新选择
            </v-btn>
          </div>
        </AppPanel>

        <div class="at-stack">
          <AppPanel title="转换参数" subtitle="默认参数适合大多数扫描件">
            <ConvertOptionsForm
              v-model="form"
              :capabilities="system.capabilities"
              :disabled="submitting"
            />
          </AppPanel>

          <AppPanel v-if="submitError" title="提交失败">
            <p class="new-job__error">{{ submitError }}</p>
          </AppPanel>

          <div class="new-job__submit">
            <p v-if="issue" class="new-job__issue">{{ issue }}</p>
            <v-btn variant="text" to="/jobs">取消</v-btn>
            <v-btn
              color="primary"
              size="large"
              rounded="lg"
              :loading="submitting"
              :disabled="!canSubmit"
              @click="submit"
            >
              创建转换任务
            </v-btn>
          </div>
        </div>
      </div>
    </template>
  </AppPage>
</template>

<style scoped>
.new-job__upload {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-3);
}

.new-job__upload-title {
  font-size: 18px;
  font-weight: 600;
}

.new-job__upload-desc {
  margin-top: var(--at-space-1);
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
}

.new-job__grid {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: var(--at-space-4);
  align-items: start;
}

.new-job__file-actions {
  display: flex;
  justify-content: flex-end;
  padding: var(--at-space-2) var(--at-space-3);
}

.new-job__state {
  margin-top: var(--at-space-2);
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
}

.new-job__error {
  margin-top: var(--at-space-2);
  font-size: var(--at-font-md);
  color: var(--at-text-danger);
  overflow-wrap: anywhere;
}

.new-job__submit {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--at-space-3);
  flex-wrap: wrap;
}

.new-job__issue {
  font-size: var(--at-font-md);
  color: var(--at-text-warning);
}

@media (max-width: 959px) {
  .new-job__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
