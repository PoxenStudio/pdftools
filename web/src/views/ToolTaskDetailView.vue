<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppConfirmDialog from '@/components/base/AppConfirmDialog.vue'
import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppErrorState from '@/components/base/AppErrorState.vue'
import AppPage from '@/components/base/AppPage.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import AppStatusTag from '@/components/base/AppStatusTag.vue'
import { ApiError, errorMessage } from '@/api/client'
import {
  cancelToolTask,
  deleteToolTask,
  getToolTask,
  removeWatermark,
  retryToolTask,
  toolDownloadUrl,
  toolPreviewUrl,
} from '@/api/tools'
import type { ToolTask, ToolWatermarkCandidate, ToolWatermarkPage } from '@/api/types'
import { formatBytes, formatDateTime } from '@/composables/useFormat'
import { isToolActive, toolStatusMeta } from '@/composables/useToolStatus'
import { usePolling } from '@/composables/usePolling'
import { useToastStore } from '@/stores/toast'

const route = useRoute()
const router = useRouter()
const toast = useToastStore()

const task = ref<ToolTask | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const confirmOpen = ref(false)
const confirmLoading = ref(false)

const selectedCandidates = ref<string[]>([])
const keywordsText = ref('')
const confirmAuthorized = ref(false)
const applying = ref(false)
const selectionReady = ref(false)

const taskId = computed(() => String(route.params.id ?? ''))
const statusMeta = computed(() =>
  task.value ? toolStatusMeta(task.value.status) : { label: '', semantic: 'neutral' as const },
)
const canCancel = computed(
  () => task.value !== null && (task.value.status === 'queued' || task.value.status === 'running'),
)
const canRetry = computed(
  () =>
    task.value !== null &&
    (task.value.status === 'failed' || task.value.status === 'canceled'),
)
const canDelete = computed(() => task.value !== null && !isToolActive(task.value.status))
const canDownload = computed(() => task.value?.status === 'succeeded' && Boolean(task.value?.result))

const analysis = computed(() => task.value?.analysis ?? null)
const analysisPages = computed(
  () => analysis.value?.pages.filter((page) => page.candidates.length || page.preview) ?? [],
)
const selectedSet = computed(() => new Set(selectedCandidates.value))
const selectedRectCandidates = computed(() => {
  const pages = analysis.value?.pages ?? []
  return pages
    .flatMap((page) => page.candidates)
    .filter((candidate) => candidate.rect && selectedSet.value.has(candidate.id))
})
const selectedLayerCount = computed(() => {
  const pages = analysis.value?.pages ?? []
  return pages
    .flatMap((page) => page.candidates)
    .filter((candidate) => candidate.type === 'layer' && selectedSet.value.has(candidate.id)).length
})

const poll = usePolling(() => load(true), 2000)

onMounted(() => {
  void load()
})

watch(
  () => route.params.id,
  () => {
    selectionReady.value = false
    selectedCandidates.value = []
    keywordsText.value = ''
    confirmAuthorized.value = false
    task.value = null
    void load()
  },
)

async function load(silent = false): Promise<void> {
  const requested = taskId.value
  if (!silent) {
    loading.value = true
    error.value = null
  }
  try {
    const data = await getToolTask(requested)
    if (requested !== taskId.value) {
      return
    }
    task.value = data
    error.value = null
    if (isToolActive(data.status)) {
      poll.start()
    } else {
      poll.stop()
    }
    if (data.analysis && !selectionReady.value) {
      selectedCandidates.value = data.analysis.pages
        .flatMap((page) => page.candidates)
        .filter((candidate) => candidate.selected)
        .map((candidate) => candidate.id)
      selectionReady.value = true
    }
  } catch (err) {
    if (requested !== taskId.value) {
      return
    }
    if (!silent) {
      error.value =
        err instanceof ApiError && err.status === 404
          ? '工具任务不存在或已被删除。'
          : errorMessage(err)
    }
  } finally {
    if (!silent) {
      loading.value = false
    }
  }
}

function toggleCandidate(candidate: ToolWatermarkCandidate): void {
  const next = new Set(selectedCandidates.value)
  if (next.has(candidate.id)) {
    next.delete(candidate.id)
  } else {
    next.add(candidate.id)
  }
  selectedCandidates.value = [...next]
}

function isSelected(candidate: ToolWatermarkCandidate): boolean {
  return selectedSet.value.has(candidate.id)
}

function candidateStyle(page: ToolWatermarkPage, candidate: ToolWatermarkCandidate): Record<string, string> {
  if (!candidate.rect) {
    return {}
  }
  const width = page.width || 595
  const height = page.height || 842
  const [x0, y0, x1, y1] = candidate.rect
  return {
    left: `${(x0 / width) * 100}%`,
    top: `${(y0 / height) * 100}%`,
    width: `${Math.max(0.5, ((x1 - x0) / width) * 100)}%`,
    height: `${Math.max(0.5, ((y1 - y0) / height) * 100)}%`,
  }
}

function pageRatio(page: ToolWatermarkPage): string {
  const width = page.width || 595
  const height = page.height || 842
  return `${width} / ${height}`
}

async function cancel(): Promise<void> {
  if (!task.value) {
    return
  }
  try {
    await cancelToolTask(task.value.id)
    toast.success('已请求取消工具任务')
    await load()
  } catch (err) {
    toast.error(errorMessage(err))
  }
}

async function retry(): Promise<void> {
  if (!task.value) {
    return
  }
  try {
    const next = await retryToolTask(task.value.id)
    toast.success('任务已重新排队')
    await router.push(`/tools/tasks/${next.id}`)
  } catch (err) {
    toast.error(errorMessage(err))
  }
}

async function remove(): Promise<void> {
  if (!task.value) {
    return
  }
  confirmLoading.value = true
  try {
    await deleteToolTask(task.value.id)
    confirmOpen.value = false
    toast.success('工具任务已删除')
    await router.push('/tools')
  } catch (err) {
    toast.error(errorMessage(err))
  } finally {
    confirmLoading.value = false
  }
}

function download(): void {
  if (!task.value || !canDownload.value) {
    return
  }
  window.location.href = toolDownloadUrl(task.value.id)
}

async function applyRemoval(): Promise<void> {
  if (!task.value || !analysis.value) {
    return
  }
  if (!task.value.source_upload_id) {
    toast.error('上传会话已失效，请回到工作台重新上传后再分析')
    return
  }
  if (!confirmAuthorized.value) {
    toast.error('请先确认有权处理该文档')
    return
  }
  applying.value = true
  try {
    const keywords = keywordsText.value
      .split(/[,，\n]/)
      .map((item) => item.trim())
      .filter(Boolean)
    const next = await removeWatermark({
      upload_id: task.value.source_upload_id,
      options: {
        mode: selectedLayerCount.value && !selectedRectCandidates.value.length ? 'layer' : 'auto',
        pages: 'all',
        keywords,
        rects: selectedRectCandidates.value.map((candidate) => candidate.rect as number[]),
        remove_annotations: true,
        remove_ocgs: true,
        confirm_authorized: true,
      },
    })
    toast.success('去水印任务已创建')
    await router.push(`/tools/tasks/${next.id}`)
  } catch (err) {
    toast.error(errorMessage(err))
  } finally {
    applying.value = false
  }
}

function optionEntries(): Array<[string, string]> {
  if (!task.value) {
    return []
  }
  const labels: Record<string, string> = {
    pages: '页码范围',
    mode: '处理方式',
    angle: '旋转角度',
    position: '位置',
    opacity: '透明度',
    rotation: '旋转角度',
    font_size: '字号',
    template: '页码模板',
    action: '操作',
    title: '标题',
    author: '作者',
    publisher: '出版社',
    date: '日期',
    description: '简介',
    keywords: '关键词',
    rects: '擦除区域',
    min_size: '最小边长',
    format: '格式',
    dpi: 'DPI',
    page_size: '页面尺寸',
    remove_annotations: '删除注记',
    remove_ocgs: '隐藏图层',
  }
  return Object.entries(task.value.options)
    .filter(([, value]) => value !== '' && value !== null && value !== undefined)
    .map(([key, value]) => {
      const label = labels[key] ?? key
      if (Array.isArray(value)) {
        return [label, value.length ? value.map((item) => JSON.stringify(item)).join('、') : '—']
      }
      if (typeof value === 'boolean') {
        return [label, value ? '是' : '否']
      }
      return [label, String(value)]
    })
}
</script>

<template>
  <AppPage
    :title="task ? task.name : '工具任务'"
    description="工具任务与转换任务分开排队；失败可重试，终态任务可删除。"
    :loading="loading"
    :breadcrumbs="[{ label: 'PDF 工具', to: '/tools' }, { label: '工具任务' }]"
  >
    <template #actions>
      <v-btn v-if="canCancel" variant="outlined" color="warning" @click="cancel">取消</v-btn>
      <v-btn v-if="canRetry" variant="outlined" @click="retry">重试</v-btn>
      <v-btn v-if="canDownload" color="primary" rounded="lg" @click="download">下载结果</v-btn>
      <v-btn v-if="canDelete" variant="text" color="error" @click="confirmOpen = true">删除</v-btn>
    </template>

    <AppErrorState v-if="error" title="无法打开工具任务" :message="error" @retry="load()" />

    <template v-else-if="task">
      <AppPanel title="任务状态">
        <div class="tool-task__summary">
          <div class="tool-task__status">
            <AppStatusTag :status="statusMeta.semantic" :label="statusMeta.label" />
            <span class="tool-task__id at-num">{{ task.id }}</span>
          </div>
          <v-progress-linear
            :model-value="task.progress.percent"
            color="primary"
            height="8"
            rounded
          />
          <p class="tool-task__progress at-num">
            {{ task.progress.done }} / {{ task.progress.total || '—' }} · {{ task.progress.percent.toFixed(0) }}%
          </p>
          <p v-if="task.error" class="tool-task__error" role="alert">{{ task.error }}</p>
        </div>
      </AppPanel>

      <AppPanel title="文件与参数">
        <div class="tool-task__grid">
          <section>
            <h3 class="tool-task__label">输入文件</h3>
            <ul class="tool-task__files">
              <li v-for="file in task.input.files" :key="file.name">
                <span class="tool-task__file-name" :title="file.name">{{ file.name }}</span>
                <span class="tool-task__file-meta">
                  {{ formatBytes(file.size) }} · {{ file.pages }} 页
                  <template v-if="file.encrypted"> · 已加密</template>
                </span>
              </li>
            </ul>
          </section>
          <section>
            <h3 class="tool-task__label">参数</h3>
            <dl class="tool-task__options">
              <template v-for="[label, value] in optionEntries()" :key="label">
                <dt>{{ label }}</dt>
                <dd>{{ value }}</dd>
              </template>
              <template v-if="task.has_password">
                <dt>密码</dt>
                <dd>已提供（不落盘、不展示）</dd>
              </template>
            </dl>
            <p v-if="!optionEntries().length && !task.has_password" class="tool-task__empty">
              该工具没有可调参数
            </p>
          </section>
        </div>
        <p class="tool-task__meta">
          创建 {{ formatDateTime(task.created_at) }}
          <template v-if="task.finished_at"> · 完成 {{ formatDateTime(task.finished_at) }}</template>
        </p>
      </AppPanel>

      <AppPanel v-if="task.result" title="结果">
        <div class="tool-task__result">
          <span class="tool-task__file-name">{{ task.result.download_name || task.result.file }}</span>
          <span class="tool-task__file-meta">{{ formatBytes(task.result.size) }}</span>
          <v-btn
            v-if="task.status === 'succeeded'"
            size="small"
            color="primary"
            variant="tonal"
            @click="download"
          >
            下载
          </v-btn>
        </div>
      </AppPanel>

      <AppPanel
        v-if="analysis"
        title="水印候选"
        :subtitle="`分析 ${analysis.analyzed_pages} / ${analysis.page_count} 页${analysis.truncated ? '（已截断）' : ''}`"
      >
        <AppEmptyState
          v-if="!analysisPages.length"
          icon="mdi-check-circle-outline"
          title="没有发现候选水印"
          description="可以调整页码范围后重新分析，或直接使用关键词/区域模式。"
        />
        <div v-else class="tool-task__analysis">
          <p class="tool-task__hint">
            勾选要处理的水印候选，或在下方补充关键词。删除注记与隐藏图层默认包含。
            扫描件与拍平水印只能区域擦除，可能出现色块。
          </p>
          <div class="tool-task__candidates">
            <section v-for="page in analysisPages" :key="page.page" class="tool-task__page">
              <div class="tool-task__page-head">
                <span class="tool-task__label">第 {{ page.page }} 页</span>
                <span class="tool-task__file-meta">{{ page.candidates.length }} 个候选</span>
              </div>
              <div v-if="page.preview" class="tool-task__preview">
                <img
                  :src="toolPreviewUrl(task.id, page.page)"
                  :alt="`第 ${page.page} 页预览`"
                  class="tool-task__preview-image"
                  :style="{ aspectRatio: pageRatio(page) }"
                />
                <button
                  v-for="candidate in page.candidates.filter((item) => item.rect)"
                  :key="candidate.id"
                  type="button"
                  class="tool-task__box"
                  :class="{ 'tool-task__box--active': isSelected(candidate) }"
                  :style="candidateStyle(page, candidate)"
                  :aria-label="`切换候选 ${candidate.label}`"
                  :aria-pressed="isSelected(candidate)"
                  @click="toggleCandidate(candidate)"
                />
              </div>
              <ul class="tool-task__candidate-list">
                <li v-for="candidate in page.candidates" :key="candidate.id">
                  <label class="tool-task__candidate">
                    <input
                      type="checkbox"
                      :checked="isSelected(candidate)"
                      @change="toggleCandidate(candidate)"
                    />
                    <span>{{ candidate.label }}</span>
                    <span class="tool-task__candidate-type">{{ candidate.type }}</span>
                  </label>
                </li>
              </ul>
            </section>
          </div>

          <div class="tool-task__removal">
            <v-text-field
              v-model="keywordsText"
              label="补充关键词"
              hint="多个关键词用逗号分隔；会擦除匹配的文字"
              variant="outlined"
              density="compact"
              hide-details="auto"
            />
            <v-checkbox
              v-model="confirmAuthorized"
              color="primary"
              density="compact"
              hide-details
              label="我确认有权处理此文档"
            />
            <v-btn
              color="primary"
              rounded="lg"
              :loading="applying"
              :disabled="applying"
              @click="applyRemoval"
            >
              执行去水印
            </v-btn>
          </div>
        </div>
      </AppPanel>
    </template>

    <AppConfirmDialog
      v-model="confirmOpen"
      title="删除工具任务"
      message="删除后会移除输入文件、输出结果与日志，无法恢复。"
      confirm-text="删除任务"
      danger
      :loading="confirmLoading"
      @confirm="remove"
    />
  </AppPage>
</template>

<style scoped>
.tool-task__summary {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
}

.tool-task__status {
  display: flex;
  align-items: center;
  gap: var(--at-space-3);
  flex-wrap: wrap;
}

.tool-task__id {
  font-size: var(--at-font-sm);
  color: var(--at-text-tertiary);
}

.tool-task__progress {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.tool-task__error {
  font-size: var(--at-font-md);
  color: var(--at-text-danger);
  overflow-wrap: anywhere;
}

.tool-task__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--at-space-4);
}

.tool-task__label {
  font-size: var(--at-font-sm);
  font-weight: 600;
  color: var(--at-text-secondary);
  margin-bottom: var(--at-space-2);
}

.tool-task__files {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
}

.tool-task__files li {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.tool-task__file-name {
  font-size: var(--at-font-md);
  font-weight: 600;
  overflow-wrap: anywhere;
}

.tool-task__file-meta {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.tool-task__empty {
  margin-top: var(--at-space-2);
  font-size: var(--at-font-md);
  color: var(--at-text-tertiary);
}

.tool-task__options {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: var(--at-space-1) var(--at-space-3);
  margin: 0;
  font-size: var(--at-font-md);
}

.tool-task__options dt {
  color: var(--at-text-secondary);
}

.tool-task__options dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.tool-task__meta {
  margin-top: var(--at-space-3);
  font-size: var(--at-font-sm);
  color: var(--at-text-tertiary);
}

.tool-task__result {
  display: flex;
  align-items: center;
  gap: var(--at-space-3);
  flex-wrap: wrap;
}

.tool-task__analysis {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-3);
}

.tool-task__hint {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
  line-height: var(--at-line-normal);
}

.tool-task__candidates {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
  gap: var(--at-space-3);
}

.tool-task__page {
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  padding: var(--at-space-2);
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
}

.tool-task__page-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-2);
}

.tool-task__preview {
  position: relative;
  width: 100%;
  overflow: hidden;
  border-radius: var(--at-radius-sm);
  background: var(--at-bg-soft);
}

.tool-task__preview-image {
  display: block;
  width: 100%;
  height: auto;
}

.tool-task__box {
  position: absolute;
  border: 2px solid var(--at-color-warning);
  background: color-mix(in srgb, var(--at-color-warning) 18%, transparent);
  border-radius: 2px;
  cursor: pointer;
  padding: 0;
}

.tool-task__box--active {
  border-color: var(--at-color-primary);
  background: color-mix(in srgb, var(--at-color-primary) 22%, transparent);
}

.tool-task__candidate-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--at-space-1);
  max-height: 180px;
  overflow: auto;
}

.tool-task__candidate {
  display: flex;
  align-items: center;
  gap: var(--at-space-2);
  font-size: var(--at-font-sm);
}

.tool-task__candidate-type {
  margin-left: auto;
  color: var(--at-text-tertiary);
  font-size: var(--at-font-xs);
}

.tool-task__removal {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
  align-items: flex-start;
}

@media (max-width: 959px) {
  .tool-task__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
