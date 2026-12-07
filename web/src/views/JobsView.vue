<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'

import AppConfirmDialog from '@/components/base/AppConfirmDialog.vue'
import AppPage from '@/components/base/AppPage.vue'
import AppStatusTag from '@/components/base/AppStatusTag.vue'
import AppTable, { type TableColumn } from '@/components/base/AppTable.vue'
import type { Job, JobListResponse, JobStatus } from '@/api/types'
import { errorMessage } from '@/api/client'
import { cancelJob, deleteJob, downloadUrl, listJobs, retryJob } from '@/api/jobs'
import { ENGINE_LABELS, formatBytes, formatDateTime } from '@/composables/useFormat'
import { isActiveStatus, JOB_STATUS_META, jobStatusMeta } from '@/composables/useJobStatus'
import { usePolling } from '@/composables/usePolling'
import { useToastStore } from '@/stores/toast'

const toast = useToastStore()

const STATUS_ORDER: JobStatus[] = [
  'queued',
  'running',
  'canceling',
  'succeeded',
  'partial',
  'failed',
  'canceled',
]

const statusFilters: Array<{ value: JobStatus | 'all'; label: string }> = [
  { value: 'all', label: '全部' },
  ...STATUS_ORDER.map((status) => ({ value: status, label: JOB_STATUS_META[status].label })),
]

const columns: TableColumn[] = [
  { key: 'file_name', label: '文件', minWidth: 220 },
  { key: 'status', label: '状态', minWidth: 96 },
  { key: 'progress', label: '进度', minWidth: 140 },
  { key: 'engine', label: '引擎', minWidth: 120 },
  { key: 'created_at', label: '创建时间', minWidth: 170 },
]

const status = ref<JobStatus | 'all'>('all')
const search = ref('')
const page = ref(1)
const pageSize = 20
const data = ref<JobListResponse>({ items: [], total: 0, page: 1, page_size: pageSize })
const loading = ref(true)
const error = ref<string | null>(null)

const confirmOpen = ref(false)
const confirmAction = ref<'cancel' | 'delete'>('cancel')
const confirmJob = ref<Job | null>(null)
const confirmLoading = ref(false)

let searchTimer: number | null = null
let requestSeq = 0

const confirmTitle = computed(() =>
  confirmAction.value === 'delete' ? '删除任务' : '取消转换',
)
const confirmMessage = computed(() =>
  confirmAction.value === 'delete'
    ? '删除后会移除原始 PDF、转换中间文件、EPUB、报告和日志，无法恢复。'
    : '任务会停止，已生成的中间文件保留。确定取消这次转换吗？',
)
const confirmText = computed(() => (confirmAction.value === 'delete' ? '删除任务' : '取消转换'))

async function load(silent = false): Promise<void> {
  const seq = ++requestSeq
  if (!silent) {
    loading.value = true
    error.value = null
  }
  try {
    const result = await listJobs({
      status: status.value,
      q: search.value.trim(),
      page: page.value,
      pageSize,
    })
    if (seq !== requestSeq) {
      return
    }
    data.value = result
    error.value = null
  } catch (err) {
    if (seq !== requestSeq || silent) {
      return
    }
    error.value = errorMessage(err)
  } finally {
    if (seq === requestSeq && !silent) {
      loading.value = false
    }
  }
}

const poll = usePolling(() => load(true), 3000)

onMounted(() => {
  void load()
  poll.start()
})

watch(status, () => {
  page.value = 1
  void load()
})

watch(search, () => {
  if (searchTimer !== null) {
    window.clearTimeout(searchTimer)
  }
  searchTimer = window.setTimeout(() => {
    page.value = 1
    void load()
  }, 300)
})

watch(page, () => {
  void load()
})

function rowKey(row: Job): string {
  return row.id
}

function isTerminal(job: Job): boolean {
  return !isActiveStatus(job.status)
}

function canCancel(job: Job): boolean {
  return job.status === 'queued' || job.status === 'running'
}

function canRetry(job: Job): boolean {
  return job.status === 'failed' || job.status === 'canceled' || job.status === 'partial'
}

function canDownload(job: Job): boolean {
  return Boolean(job.result.epub)
}

function askCancel(job: Job): void {
  confirmAction.value = 'cancel'
  confirmJob.value = job
  confirmOpen.value = true
}

function askDelete(job: Job): void {
  confirmAction.value = 'delete'
  confirmJob.value = job
  confirmOpen.value = true
}

async function runConfirm(): Promise<void> {
  const job = confirmJob.value
  if (!job) {
    return
  }
  confirmLoading.value = true
  try {
    if (confirmAction.value === 'delete') {
      await deleteJob(job.id)
      toast.success('任务已删除')
    } else {
      await cancelJob(job.id)
      toast.success('已请求取消转换')
    }
    confirmOpen.value = false
    await load(true)
  } catch (err) {
    toast.error(errorMessage(err))
  } finally {
    confirmLoading.value = false
  }
}

async function retry(job: Job): Promise<void> {
  try {
    await retryJob(job.id)
    toast.success('任务已重新排队')
    await load(true)
  } catch (err) {
    toast.error(errorMessage(err))
  }
}

function download(job: Job): void {
  if (!canDownload(job)) {
    return
  }
  window.location.href = downloadUrl(job.id)
}
</script>

<template>
  <AppPage
    title="任务"
    description="查看转换进度、下载 EPUB，或清理已完成的任务。列表每 3 秒刷新。"
  >
    <template #actions>
      <v-btn color="primary" rounded="lg" prepend-icon="mdi-plus" to="/jobs/new">
        新建转换
      </v-btn>
    </template>

    <div class="jobs__filters">
      <div class="at-pillbar" role="group" aria-label="按状态筛选">
        <button
          v-for="filter in statusFilters"
          :key="filter.value"
          type="button"
          class="at-pill"
          :class="{ 'at-pill--active': status === filter.value }"
          :aria-pressed="status === filter.value"
          @click="status = filter.value"
        >
          {{ filter.label }}
        </button>
      </div>
      <v-text-field
        v-model="search"
        class="jobs__search"
        density="compact"
        placeholder="搜索文件名"
        aria-label="搜索文件名"
        prepend-inner-icon="mdi-magnify"
        variant="outlined"
        clearable
        hide-details
      />
    </div>

    <AppTable
      :columns="columns"
      :rows="data.items"
      :row-key="rowKey"
      :loading="loading"
      :error="error"
      :total="data.total"
      :page="page"
      :page-size="pageSize"
      empty-text="没有符合条件的任务"
      @update:page="page = $event"
      @retry="load()"
    >
      <template #cell-file_name="{ row }">
        <span class="jobs__file">
          <span class="jobs__file-name" :title="row.file_name">{{ row.file_name }}</span>
          <span class="jobs__file-meta">{{ formatBytes(row.file_size) }}</span>
        </span>
      </template>
      <template #cell-status="{ row }">
        <AppStatusTag
          :status="jobStatusMeta(row.status).semantic"
          :label="jobStatusMeta(row.status).label"
        />
      </template>
      <template #cell-progress="{ row }">
        <span class="jobs__progress at-num">
          {{ row.progress.done }} / {{ row.progress.total }} 页 · {{ row.progress.percent.toFixed(0) }}%
        </span>
      </template>
      <template #cell-engine="{ row }">
        {{ ENGINE_LABELS[row.engine] }}
      </template>
      <template #cell-created_at="{ row }">
        <span class="at-num">{{ formatDateTime(row.created_at) }}</span>
      </template>
      <template #row-actions="{ row }">
        <div class="jobs__actions">
          <v-btn size="small" variant="text" :to="`/jobs/${row.id}`">查看</v-btn>
          <v-btn
            v-if="canDownload(row)"
            size="small"
            variant="text"
            color="primary"
            @click="download(row)"
          >
            下载
          </v-btn>
          <v-btn
            v-if="canCancel(row)"
            size="small"
            variant="text"
            color="warning"
            @click="askCancel(row)"
          >
            取消转换
          </v-btn>
          <v-btn
            v-if="canRetry(row)"
            size="small"
            variant="text"
            @click="retry(row)"
          >
            重试
          </v-btn>
          <v-btn
            v-if="isTerminal(row)"
            size="small"
            variant="text"
            color="error"
            @click="askDelete(row)"
          >
            删除任务
          </v-btn>
        </div>
      </template>
      <template #empty>
        <v-btn variant="text" color="primary" to="/">回到工作台</v-btn>
      </template>
    </AppTable>

    <AppConfirmDialog
      v-model="confirmOpen"
      :title="confirmTitle"
      :message="confirmMessage"
      :confirm-text="confirmText"
      :danger="confirmAction === 'delete'"
      :loading="confirmLoading"
      @confirm="runConfirm"
    />
  </AppPage>
</template>

<style scoped>
.jobs__filters {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: var(--at-space-3);
  flex-wrap: wrap;
}

.jobs__search {
  max-width: 280px;
  min-width: 200px;
}

.jobs__file {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.jobs__file-name {
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.jobs__file-meta,
.jobs__progress {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.jobs__actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 2px;
  flex-wrap: nowrap;
}
</style>
