<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppErrorState from '@/components/base/AppErrorState.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import AppStatusTag from '@/components/base/AppStatusTag.vue'
import UploadDropzone from '@/components/business/UploadDropzone.vue'
import { QUICK_TOOLS, type ToolDefinition } from '@/components/business/toolCatalog'
import { errorMessage } from '@/api/client'
import { listJobs } from '@/api/jobs'
import type { Job } from '@/api/types'
import { createUpload } from '@/api/uploads'
import { formatDateTime } from '@/composables/useFormat'
import { jobStatusMeta } from '@/composables/useJobStatus'
import { useToastStore } from '@/stores/toast'

const route = useRoute()
const router = useRouter()
const toast = useToastStore()

const uploading = ref(false)
const uploadError = ref<string | null>(null)
const uploadAnchor = ref<HTMLElement | null>(null)

const recent = ref<Job[]>([])
const recentLoading = ref(false)
const recentError = ref<string | null>(null)

onMounted(() => {
  void loadRecent()
})

async function loadRecent(): Promise<void> {
  recentLoading.value = true
  recentError.value = null
  try {
    const data = await listJobs({ page: 1, pageSize: 3 })
    recent.value = data.items
  } catch (error) {
    recentError.value = errorMessage(error)
  } finally {
    recentLoading.value = false
  }
}

async function onFiles(files: File[]): Promise<void> {
  if (!files.length) {
    return
  }
  uploading.value = true
  uploadError.value = null
  try {
    const session = await createUpload(files)
    toast.success('上传完成，正在打开工作区')
    const requested = typeof route.query.tool === 'string' ? route.query.tool : ''
    await router.push({
      path: `/workspace/${session.id}`,
      query: requested ? { tool: requested } : {},
    })
  } catch (error) {
    uploadError.value = errorMessage(error)
    toast.error(uploadError.value)
  } finally {
    uploading.value = false
  }
}

function onQuickTool(tool: ToolDefinition): void {
  if (tool.available) {
    void router.replace({ path: '/', query: { tool: tool.id } })
    uploadAnchor.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    return
  }
  toast.show(`${tool.name}将在 ${tool.reason ?? '后续版本'} 提供`, 'info')
}
</script>

<template>
  <div class="home">
    <section class="home__hero">
      <p class="home__eyebrow">PDF → EPUB</p>
      <h1 class="home__title">把 PDF 变成可读的 EPUB</h1>
      <p class="home__subtitle">
        扫描件与文本 PDF 都可以转换。文件只在本机处理，不会发送到第三方服务。
      </p>

      <div ref="uploadAnchor" class="home__upload">
        <UploadDropzone
          :disabled="uploading"
          :multiple="true"
          @files="onFiles"
          @error="toast.show($event, 'info')"
        />
        <p v-if="uploading" class="home__upload-state" aria-live="polite">
          正在上传并解析 PDF，请稍候…
        </p>
        <p v-if="uploadError" class="home__upload-error" role="alert">{{ uploadError }}</p>
      </div>

      <div class="home__quick">
        <button
          v-for="tool in QUICK_TOOLS"
          :key="tool.id"
          type="button"
          class="quick-tool"
          :class="{ 'quick-tool--disabled': !tool.available }"
          @click="onQuickTool(tool)"
        >
          <v-icon :icon="tool.icon" size="22" class="quick-tool__icon" />
          <span class="quick-tool__name">{{ tool.name }}</span>
          <span class="quick-tool__desc">{{ tool.description }}</span>
        </button>
      </div>
    </section>

    <section class="home__recent">
      <AppPanel title="最近任务" subtitle="最近 3 条转换或工具任务">
        <template #actions>
          <v-btn variant="text" to="/jobs">查看全部</v-btn>
        </template>
        <AppErrorState v-if="recentError" :message="recentError" @retry="loadRecent" />
        <div v-else-if="recentLoading" class="home__recent-loading" aria-live="polite">
          <v-progress-linear indeterminate color="primary" />
        </div>
        <AppEmptyState
          v-else-if="!recent.length"
          icon="mdi-clock-outline"
          title="还没有任务"
          description="上传一份 PDF，从转 EPUB 开始。"
        />
        <ul v-else class="home__recent-list">
          <li v-for="job in recent" :key="job.id">
            <router-link :to="`/jobs/${job.id}`" class="recent-item">
              <span class="recent-item__main">
                <span class="recent-item__name" :title="job.file_name">{{ job.file_name }}</span>
                <span class="recent-item__meta">
                  {{ formatDateTime(job.created_at) }} · {{ job.progress.percent.toFixed(0) }}%
                </span>
              </span>
              <AppStatusTag
                :status="jobStatusMeta(job.status).semantic"
                :label="jobStatusMeta(job.status).label"
              />
            </router-link>
          </li>
        </ul>
      </AppPanel>
    </section>
  </div>
</template>

<style scoped>
.home {
  max-width: 1200px;
  margin: 0 auto;
  padding: var(--at-space-8) var(--at-space-6) var(--at-space-8);
  display: flex;
  flex-direction: column;
  gap: var(--at-space-8);
}

.home__hero {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: var(--at-space-3);
  max-width: 880px;
  margin: 0 auto;
  text-align: center;
  padding-top: var(--at-space-6);
}

.home__eyebrow {
  font-size: var(--at-font-sm);
  font-weight: 600;
  letter-spacing: 0.08em;
  text-transform: uppercase;
  color: var(--at-color-primary);
}

.home__title {
  font-size: var(--at-font-3xl);
  font-weight: 600;
  line-height: var(--at-line-tight);
  letter-spacing: -0.02em;
}

.home__subtitle {
  max-width: 640px;
  font-size: var(--at-font-lg);
  color: var(--at-text-secondary);
}

.home__upload {
  width: 100%;
  margin-top: var(--at-space-5);
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
}

.home__upload-state {
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
  text-align: center;
}

.home__upload-error {
  font-size: var(--at-font-md);
  color: var(--at-color-danger);
  overflow-wrap: anywhere;
}

.home__quick {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--at-space-3);
  width: 100%;
  margin-top: var(--at-space-4);
}

.quick-tool {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--at-space-1);
  padding: var(--at-space-3) var(--at-space-4);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-lg);
  background: var(--at-bg-surface);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease;
}

.quick-tool:hover {
  border-color: var(--at-color-primary);
}

.quick-tool--disabled {
  background: var(--at-bg-soft);
}

.quick-tool--disabled .quick-tool__icon {
  color: var(--at-text-muted);
}

.quick-tool__icon {
  color: var(--at-color-primary);
}

.quick-tool__name {
  font-size: var(--at-font-md);
  font-weight: 600;
}

.quick-tool__desc {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
  line-height: var(--at-line-normal);
}

.home__recent {
  max-width: 960px;
  width: 100%;
  margin: 0 auto;
}

.home__recent-loading {
  padding: var(--at-space-6) var(--at-space-4);
}

.home__recent-list {
  list-style: none;
  margin: 0;
  padding: 0;
}

.recent-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  padding: var(--at-space-3) var(--at-space-4);
  border-bottom: 1px solid var(--at-border-soft);
  transition: background 0.15s ease;
}

.recent-item:hover {
  background: var(--at-bg-soft);
}

.recent-item__main {
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.recent-item__name {
  font-size: var(--at-font-md);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.recent-item__meta {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
  font-variant-numeric: tabular-nums;
}

@media (max-width: 959px) {
  .home {
    padding: var(--at-space-6) var(--at-space-4);
  }

  .home__quick {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 599px) {
  .home__title {
    font-size: var(--at-font-2xl);
  }

  .home__quick {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
