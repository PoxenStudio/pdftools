<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppConfirmDialog from '@/components/base/AppConfirmDialog.vue'
import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppErrorState from '@/components/base/AppErrorState.vue'
import AppPage from '@/components/base/AppPage.vue'
import WorkspaceConsole from '@/components/business/WorkspaceConsole.vue'
import { ApiError, errorMessage } from '@/api/client'
import type { Job, ToolTask, UploadSession } from '@/api/types'
import { deleteUpload, getUpload } from '@/api/uploads'
import { formatDateTime } from '@/composables/useFormat'
import { useToastStore } from '@/stores/toast'

const route = useRoute()
const router = useRouter()
const toast = useToastStore()

const loading = ref(true)
const error = ref<string | null>(null)
const session = ref<UploadSession | null>(null)
const deleteOpen = ref(false)
const deleting = ref(false)

const uploadId = computed(() => String(route.params.uploadId ?? ''))
const initialTool = computed(() =>
  typeof route.query.tool === 'string' && route.query.tool ? route.query.tool : 'convert-epub',
)
const title = computed(() => {
  if (!session.value) {
    return '工作区'
  }
  if (session.value.files.length === 1) {
    return session.value.files[0].name
  }
  return `${session.value.files.length} 个文件`
})
const expired = computed(() => session.value?.status === 'expired')
const consumed = computed(() => session.value?.status === 'consumed')
const canDelete = computed(() => session.value?.status === 'uploaded')

onMounted(() => {
  void load()
})

async function load(): Promise<void> {
  loading.value = true
  error.value = null
  try {
    session.value = await getUpload(uploadId.value)
  } catch (err) {
    session.value = null
    error.value =
      err instanceof ApiError && err.status === 404
        ? '上传会话不存在或已过期，请回到工作台重新上传。'
        : errorMessage(err)
  } finally {
    loading.value = false
  }
}

function onSubmitted(job: Job): void {
  void router.push(`/jobs/${job.id}`)
}

function onToolSubmitted(task: ToolTask): void {
  void router.push(`/tools/tasks/${task.id}`)
}

async function confirmDelete(): Promise<void> {
  if (!session.value) {
    return
  }
  deleting.value = true
  try {
    await deleteUpload(session.value.id)
    deleteOpen.value = false
    toast.success('上传会话已删除')
    await router.push('/')
  } catch (err) {
    toast.error(errorMessage(err))
  } finally {
    deleting.value = false
  }
}
</script>

<template>
  <AppPage
    :title="title"
    :loading="loading"
    :breadcrumbs="[{ label: '工作台', to: '/' }, { label: '工作区' }]"
  >
    <template #actions>
      <v-btn variant="text" to="/">重新上传</v-btn>
      <v-btn
        v-if="canDelete"
        variant="outlined"
        color="error"
        @click="deleteOpen = true"
      >
        删除会话
      </v-btn>
    </template>

    <AppErrorState v-if="error" title="无法打开工作区" :message="error" @retry="load" />

    <template v-else-if="session">
      <AppEmptyState
        v-if="consumed"
        icon="mdi-check-circle-outline"
        title="该上传会话已用于创建任务"
        description="临时文件会在保留期内清理，任务不受影响。"
      >
        <v-btn color="primary" rounded="lg" to="/jobs">查看任务</v-btn>
      </AppEmptyState>

      <AppEmptyState
        v-else-if="expired"
        icon="mdi-timer-off-outline"
        title="上传会话已过期"
        description="临时文件已清理，请重新上传 PDF。"
      >
        <v-btn color="primary" rounded="lg" to="/">重新上传</v-btn>
      </AppEmptyState>

      <WorkspaceConsole
        v-else
        :session="session"
        :initial-tool="initialTool"
        @submitted="onSubmitted"
        @submitted-tool="onToolSubmitted"
      />

      <p class="workspace-detail__expiry">
        上传会话保留至 {{ formatDateTime(session.expires_at) }}，过期后临时文件会自动清理。
      </p>
    </template>

    <AppConfirmDialog
      v-model="deleteOpen"
      title="删除上传会话"
      message="删除后会移除本次上传的临时文件；已创建的任务、EPUB 和报告不受影响。"
      confirm-text="删除会话"
      danger
      :loading="deleting"
      @confirm="confirmDelete"
    />
  </AppPage>
</template>

<style scoped>
.workspace-detail__expiry {
  font-size: var(--at-font-sm);
  color: var(--at-text-tertiary);
}
</style>
