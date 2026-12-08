<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppCodeBlock from '@/components/base/AppCodeBlock.vue'
import AppConfirmDialog from '@/components/base/AppConfirmDialog.vue'
import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppErrorState from '@/components/base/AppErrorState.vue'
import AppPage from '@/components/base/AppPage.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import AppStatusTag from '@/components/base/AppStatusTag.vue'
import JobProgress from '@/components/business/JobProgress.vue'
import { ApiError, errorMessage } from '@/api/client'
import {
  cancelJob,
  deleteJob,
  downloadUrl,
  getJob,
  getLog,
  getPage,
  getReport,
  logUrl,
  reportUrl,
  retryJob,
} from '@/api/jobs'
import type { Job, PagePreview, ReportData } from '@/api/types'
import {
  ENGINE_LABELS,
  formatBytes,
  formatDateTime,
  formatDuration,
} from '@/composables/useFormat'
import { isActiveStatus, jobStatusMeta } from '@/composables/useJobStatus'
import { usePolling } from '@/composables/usePolling'
import { useToastStore } from '@/stores/toast'

type DetailTab = 'overview' | 'pages' | 'report' | 'log'

const SPLIT_LABELS = {
  auto: '自动',
  heading: '按标题',
  regex: '按正则',
  fixed: '固定页数',
}

const HEADER_FOOTER_LABELS = {
  auto: '自动识别并删除',
  strip: '强制删除',
  keep: '保留',
}

const tabs: Array<{ id: DetailTab; label: string }> = [
  { id: 'overview', label: '概览' },
  { id: 'pages', label: '页面' },
  { id: 'report', label: '报告' },
  { id: 'log', label: '日志' },
]

const route = useRoute()
const router = useRouter()
const toast = useToastStore()

const jobId = computed(() => String(route.params.id ?? ''))
const job = ref<Job | null>(null)
const loading = ref(true)
const error = ref<string | null>(null)
const tab = ref<DetailTab>('overview')

const confirmOpen = ref(false)
const confirmAction = ref<'cancel' | 'delete'>('cancel')
const confirmLoading = ref(false)

const retryOpen = ref(false)
const retryLoading = ref(false)
const retrySkip = ref('')
const retryDrop = ref('')
const retryMaxPages = ref(0)
const retryFormula = ref(false)

const pageNumber = ref(1)
const pageInput = ref('1')
const pagePreview = ref<PagePreview | null>(null)
const pageLoading = ref(false)
const pageError = ref<string | null>(null)
const imageFailed = ref(false)

const report = ref<ReportData | null>(null)
const reportLoading = ref(false)
const reportError = ref<string | null>(null)

const logText = ref('')
const logLoading = ref(false)
const logError = ref<string | null>(null)
const logPaused = ref(false)
const autoScroll = ref(true)
const logBox = ref<HTMLElement | null>(null)

let logSeq = 0
let reportSeq = 0

const title = computed(() => job.value?.file_name ?? '任务详情')
const description = computed(() => {
  if (!job.value) {
    return ''
  }
  return `${ENGINE_LABELS[job.value.engine]} · 创建于 ${formatDateTime(job.value.created_at)}`
})
const statusMeta = computed(() => (job.value ? jobStatusMeta(job.value.status) : null))
const isActive = computed(() => (job.value ? isActiveStatus(job.value.status) : false))
const canCancel = computed(
  () => job.value?.status === 'queued' || job.value?.status === 'running',
)
const canRetry = computed(
  () =>
    job.value?.status === 'failed' ||
    job.value?.status === 'canceled' ||
    job.value?.status === 'partial',
)
const canDelete = computed(() => Boolean(job.value) && !isActive.value)
const hasEpub = computed(() => Boolean(job.value?.result.epub))
const totalPages = computed(() => job.value?.progress.total ?? 0)

const confirmTitle = computed(() =>
  confirmAction.value === 'delete' ? '删除任务' : '取消转换',
)
const confirmMessage = computed(() =>
  confirmAction.value === 'delete'
    ? '删除后会移除原始 PDF、转换中间文件、EPUB、报告和日志，无法恢复。'
    : '任务会停止，已生成的中间文件保留。确定取消这次转换吗？',
)
const confirmText = computed(() => (confirmAction.value === 'delete' ? '删除任务' : '取消转换'))

const reportText = computed(() =>
  report.value ? JSON.stringify(report.value, null, 2) : '',
)

const infoRows = computed(() => {
  if (!job.value) {
    return []
  }
  return [
    { label: '任务 ID', value: job.value.id, mono: true },
    { label: '文件', value: job.value.file_name },
    { label: '大小', value: formatBytes(job.value.file_size) },
    { label: '引擎', value: ENGINE_LABELS[job.value.engine] },
    { label: '创建时间', value: formatDateTime(job.value.created_at) },
    { label: '开始时间', value: formatDateTime(job.value.started_at) },
    { label: '结束时间', value: formatDateTime(job.value.finished_at) },
    { label: '用时', value: formatDuration(job.value.started_at, job.value.finished_at) },
  ]
})

const optionRows = computed(() => {
  if (!job.value) {
    return []
  }
  const options = job.value.options
  return [
    { label: '渲染 DPI', value: String(options.dpi) },
    { label: '语言', value: options.lang === 'zh' ? '中文' : '英文' },
    { label: '目录层级', value: `${options.toc_depth} 级` },
    { label: '章节切分', value: SPLIT_LABELS[options.chapter_split] },
    { label: '页眉页脚', value: HEADER_FOOTER_LABELS[options.page_header_footer] },
    { label: '跳过识别', value: options.skip_pages || '无' },
    { label: '删除页面', value: options.drop_pages || '无' },
    { label: '处理页数', value: options.max_pages > 0 ? `前 ${options.max_pages} 页` : '全部' },
    { label: '远程接口', value: options.allow_remote ? '允许' : '不允许' },
  ]
})

const metadataRows = computed(() => {
  if (!job.value) {
    return []
  }
  const metadata = job.value.metadata
  return [
    { label: '书名', value: metadata.title || '—' },
    { label: '作者', value: metadata.author || '—' },
    { label: '出版社', value: metadata.publisher || '—' },
    { label: '出版时间', value: metadata.date || '—' },
    { label: '简介', value: metadata.description || '—' },
  ]
})

const poll = usePolling(async () => {
  if (job.value && isActiveStatus(job.value.status)) {
    await fetchJob(true)
  }
}, 1000)

const logPoll = usePolling(async () => {
  if (!logPaused.value) {
    await loadLog(true)
  }
}, 2000)

onMounted(async () => {
  await fetchJob()
  poll.start()
})

watch(jobId, async () => {
  if (!jobId.value) {
    return
  }
  resetPageState()
  report.value = null
  logText.value = ''
  await fetchJob()
})

watch(tab, (value) => {
  if (value === 'pages' && !pagePreview.value && !pageLoading.value) {
    void loadPage(pageNumber.value)
  }
  if (value === 'report') {
    void loadReport()
  }
  if (value === 'log') {
    void loadLog()
    logPoll.start()
  } else {
    logPoll.stop()
  }
})

watch(
  () => job.value?.status,
  (next, prev) => {
    if (!next || !prev || !isActiveStatus(prev) || isActiveStatus(next)) {
      return
    }
    if (tab.value === 'pages' && pagePreview.value) {
      void loadPage(pageNumber.value)
    }
    if (tab.value === 'report') {
      void loadReport()
    }
    if (tab.value === 'log') {
      void loadLog()
    }
  },
)

watch(
  () => job.value?.progress.done,
  () => {
    if (
      tab.value === 'pages' &&
      !pageLoading.value &&
      (!pagePreview.value || pagePreview.value.status !== 'ok')
    ) {
      void loadPage(pageNumber.value)
    }
  },
)

watch(pageNumber, (value) => {
  pageInput.value = String(value)
})

watch(logText, () => {
  if (autoScroll.value) {
    scrollLog()
  }
})

async function fetchJob(silent = false): Promise<void> {
  if (!silent) {
    loading.value = true
    error.value = null
  }
  try {
    job.value = await getJob(jobId.value)
    error.value = null
  } catch (err) {
    if (!silent) {
      error.value =
        err instanceof ApiError && err.status === 404
          ? '任务不存在或已删除，请回到任务列表查看。'
          : errorMessage(err)
    }
  } finally {
    if (!silent) {
      loading.value = false
    }
  }
}

function resetPageState(): void {
  pageNumber.value = 1
  pageInput.value = '1'
  pagePreview.value = null
  pageError.value = null
  pageLoading.value = false
  imageFailed.value = false
}

async function loadPage(target: number): Promise<void> {
  if (!job.value) {
    return
  }
  if (totalPages.value <= 0) {
    pagePreview.value = null
    pageError.value = null
    return
  }
  const next = Math.min(totalPages.value, Math.max(1, Math.trunc(target) || 1))
  pageNumber.value = next
  pageLoading.value = true
  pageError.value = null
  imageFailed.value = false
  try {
    pagePreview.value = await getPage(jobId.value, next)
  } catch (err) {
    pagePreview.value = null
    pageError.value =
      err instanceof ApiError && err.code === 'page_not_ready'
        ? '该页尚未完成，转换进行中会逐步可预览。'
        : errorMessage(err)
  } finally {
    pageLoading.value = false
  }
}

function commitPageInput(): void {
  const parsed = Number(pageInput.value)
  void loadPage(Number.isFinite(parsed) ? parsed : 1)
}

function stepPage(delta: number): void {
  void loadPage(pageNumber.value + delta)
}

function firstPage(): void {
  void loadPage(1)
}

function lastPage(): void {
  void loadPage(totalPages.value)
}

function jumpToPage(target: number): void {
  tab.value = 'pages'
  void loadPage(target)
}

function pageStatusLabel(status: string): string {
  if (status === 'fallback') return '识别失败，已回退图片'
  if (status === 'ok') return '成功'
  if (status === 'failed') return '失败'
  return status
}

async function loadReport(): Promise<void> {
  if (!jobId.value) {
    return
  }
  if (job.value && isActiveStatus(job.value.status)) {
    report.value = null
    reportError.value = null
    return
  }
  const seq = ++reportSeq
  reportLoading.value = true
  reportError.value = null
  try {
    const data = await getReport(jobId.value)
    if (seq === reportSeq) {
      report.value = data
    }
  } catch (err) {
    if (seq === reportSeq) {
      report.value = null
      reportError.value = errorMessage(err)
    }
  } finally {
    if (seq === reportSeq) {
      reportLoading.value = false
    }
  }
}

async function loadLog(silent = false): Promise<void> {
  if (!jobId.value) {
    return
  }
  const seq = ++logSeq
  if (!silent) {
    logLoading.value = true
    logError.value = null
  }
  try {
    const text = await getLog(jobId.value, 500)
    if (seq !== logSeq) {
      return
    }
    logText.value = text
    logError.value = null
  } catch (err) {
    if (seq !== logSeq || silent) {
      return
    }
    logError.value = errorMessage(err)
  } finally {
    if (seq === logSeq && !silent) {
      logLoading.value = false
    }
  }
}

function scrollLog(): void {
  void nextTick(() => {
    const element = logBox.value
    if (element) {
      element.scrollTop = element.scrollHeight
    }
  })
}

function togglePause(): void {
  logPaused.value = !logPaused.value
}

function askCancel(): void {
  confirmAction.value = 'cancel'
  confirmOpen.value = true
}

function askDelete(): void {
  confirmAction.value = 'delete'
  confirmOpen.value = true
}

async function runConfirm(): Promise<void> {
  if (!job.value) {
    return
  }
  confirmLoading.value = true
  try {
    if (confirmAction.value === 'delete') {
      await deleteJob(job.value.id)
      confirmOpen.value = false
      toast.success('任务已删除')
      await router.push('/jobs')
      return
    }
    job.value = await cancelJob(job.value.id)
    confirmOpen.value = false
    toast.success('已请求取消转换')
  } catch (err) {
    toast.error(errorMessage(err))
  } finally {
    confirmLoading.value = false
  }
}

function askRetry(): void {
  if (!job.value) {
    return
  }
  retrySkip.value = job.value.options.skip_pages ?? ''
  retryDrop.value = job.value.options.drop_pages ?? ''
  retryMaxPages.value = job.value.options.max_pages ?? 0
  retryFormula.value = job.value.options.formula ?? false
  retryOpen.value = true
}

function onRetryTestMode(value: unknown): void {
  retryMaxPages.value = value ? retryMaxPages.value || 10 : 0
}

function onRetryTestPages(value: unknown): void {
  const parsed = Number(value)
  retryMaxPages.value = Number.isFinite(parsed) ? Math.max(1, Math.trunc(parsed)) : 10
}

async function retry(): Promise<void> {
  if (!job.value) {
    return
  }
  retryLoading.value = true
  try {
    job.value = await retryJob(job.value.id, {
      skip_pages: retrySkip.value,
      drop_pages: retryDrop.value,
      max_pages: retryMaxPages.value,
      formula: retryFormula.value,
    })
    retryOpen.value = false
    tab.value = 'overview'
    toast.success('任务已重新排队')
  } catch (err) {
    toast.error(errorMessage(err))
  } finally {
    retryLoading.value = false
  }
}

function downloadEpub(): void {
  if (!job.value || !hasEpub.value) {
    return
  }
  window.location.href = downloadUrl(job.value.id)
}
</script>

<template>
  <AppPage :title="title" :description="description" :loading="loading" max-width="1200">
    <template #actions>
      <AppStatusTag
        v-if="statusMeta"
        :status="statusMeta.semantic"
        :label="statusMeta.label"
      />
      <v-btn
        v-if="hasEpub"
        color="primary"
        rounded="lg"
        prepend-icon="mdi-download"
        @click="downloadEpub"
      >
        下载 EPUB
      </v-btn>
      <v-btn v-if="canCancel" variant="outlined" color="warning" @click="askCancel">
        取消转换
      </v-btn>
      <v-btn v-if="canRetry" variant="outlined" @click="askRetry">重试</v-btn>
      <v-btn v-if="canDelete" variant="text" color="error" @click="askDelete">
        删除任务
      </v-btn>
    </template>

    <AppErrorState
      v-if="error"
      title="无法打开任务"
      :message="error"
      @retry="fetchJob()"
    />

    <template v-else-if="job">
      <div class="job-tabs at-tabbar" role="tablist">
        <button
          v-for="item in tabs"
          :key="item.id"
          type="button"
          class="at-tab"
          :class="{ 'at-tab--active': tab === item.id }"
          :id="`job-tab-${item.id}`"
          role="tab"
          :aria-selected="tab === item.id"
          :aria-controls="`job-panel-${item.id}`"
          @click="tab = item.id"
        >
          {{ item.label }}
        </button>
      </div>

      <div
        v-if="tab === 'overview'"
        id="job-panel-overview"
        class="at-stack"
        role="tabpanel"
        aria-labelledby="job-tab-overview"
        tabindex="0"
      >
        <AppPanel title="进度">
          <JobProgress :job="job" />
        </AppPanel>

        <AppPanel v-if="job.error" title="失败原因">
          <p class="job-detail__error">{{ job.error }}</p>
        </AppPanel>

        <AppPanel v-if="job.warnings.length" title="警告">
          <ul class="job-detail__list">
            <li v-for="(warning, index) in job.warnings" :key="index">{{ warning }}</li>
          </ul>
        </AppPanel>

        <AppPanel v-if="job.failed_pages.length" title="失败页">
          <p class="job-detail__hint">
            以下页面没有成功解析，可重试任务或逐页查看识别结果。
          </p>
          <div class="job-detail__chips">
            <v-btn
              v-for="pageNo in job.failed_pages"
              :key="pageNo"
              size="small"
              variant="tonal"
              color="warning"
              @click="jumpToPage(pageNo)"
            >
              第 {{ pageNo }} 页
            </v-btn>
          </div>
        </AppPanel>

        <AppPanel v-if="job.fallback_pages?.length" title="回退页">
          <p class="job-detail__hint">
            以下页面公式识别失败，已回退为原页图片。
          </p>
          <div class="job-detail__chips">
            <v-btn
              v-for="pageNo in job.fallback_pages"
              :key="pageNo"
              size="small"
              variant="tonal"
              color="info"
              @click="jumpToPage(pageNo)"
            >
              第 {{ pageNo }} 页
            </v-btn>
          </div>
        </AppPanel>

        <div class="job-detail__grid">
          <AppPanel title="基本信息">
            <dl class="job-detail__rows">
              <div v-for="row in infoRows" :key="row.label" class="job-detail__row">
                <dt>{{ row.label }}</dt>
                <dd :class="{ 'at-mono': row.mono }">{{ row.value }}</dd>
              </div>
            </dl>
          </AppPanel>

          <AppPanel title="转换参数">
            <dl class="job-detail__rows">
              <div v-for="row in optionRows" :key="row.label" class="job-detail__row">
                <dt>{{ row.label }}</dt>
                <dd>{{ row.value }}</dd>
              </div>
            </dl>
          </AppPanel>
        </div>

        <AppPanel title="元数据">
          <dl class="job-detail__rows">
            <div v-for="row in metadataRows" :key="row.label" class="job-detail__row">
              <dt>{{ row.label }}</dt>
              <dd>{{ row.value }}</dd>
            </div>
          </dl>
        </AppPanel>

        <AppPanel v-if="hasEpub" title="输出">
          <div class="job-detail__output">
            <p class="job-detail__hint">
              EPUB 已生成，可直接下载。报告可在「报告」页签查看或下载 JSON。
            </p>
            <v-btn color="primary" rounded="lg" prepend-icon="mdi-download" @click="downloadEpub">
              下载 EPUB
            </v-btn>
          </div>
        </AppPanel>
      </div>

      <div
        v-else-if="tab === 'pages'"
        id="job-panel-pages"
        class="job-pages"
        role="tabpanel"
        aria-labelledby="job-tab-pages"
        tabindex="0"
      >
        <AppPanel title="页面预览" :subtitle="`共 ${totalPages} 页`">
          <div class="job-pages__toolbar">
            <v-btn
              variant="text"
              size="small"
              icon="mdi-page-first"
              aria-label="第一页"
              :disabled="pageNumber <= 1"
              @click="firstPage"
            />
            <v-btn
              variant="text"
              size="small"
              icon="mdi-chevron-left"
              aria-label="上一页"
              :disabled="pageNumber <= 1"
              @click="stepPage(-1)"
            />
            <v-text-field
              v-model="pageInput"
              class="job-pages__input"
              type="number"
              min="1"
              :max="Math.max(1, totalPages)"
              density="compact"
              variant="outlined"
              hide-details
              aria-label="页码"
              @change="commitPageInput"
              @keydown.enter="commitPageInput"
            />
            <span class="job-pages__total">/ {{ totalPages }} 页</span>
            <v-btn
              variant="text"
              size="small"
              icon="mdi-chevron-right"
              aria-label="下一页"
              :disabled="pageNumber >= totalPages"
              @click="stepPage(1)"
            />
            <v-btn
              variant="text"
              size="small"
              icon="mdi-page-last"
              aria-label="最后一页"
              :disabled="pageNumber >= totalPages"
              @click="lastPage"
            />
            <span v-if="pagePreview" class="job-pages__meta">
              {{ pageStatusLabel(pagePreview.status) }} · {{ pagePreview.engine }}
            </span>
          </div>

          <AppEmptyState
            v-if="totalPages <= 0"
            icon="mdi-file-eye-outline"
            title="还没有可预览的页面"
            description="转换开始后，完成的页面会逐步出现在这里。"
          />

          <div v-else-if="pageLoading" class="job-pages__loading" aria-live="polite">
            <v-progress-linear indeterminate color="primary" />
            <p class="job-detail__hint">正在加载第 {{ pageNumber }} 页…</p>
          </div>

          <div v-else-if="pageError" class="job-pages__notice">
            <p>{{ pageError }}</p>
            <v-btn variant="outlined" size="small" @click="loadPage(pageNumber)">重新加载</v-btn>
          </div>

          <div v-else-if="pagePreview" class="job-pages__grid">
            <section class="job-pages__pane">
              <h3 class="job-pages__pane-title">原页图</h3>
              <img
                v-if="!imageFailed"
                class="job-pages__image"
                :src="pagePreview.image_url"
                :alt="`第 ${pagePreview.page} 页原图`"
                @error="imageFailed = true"
              />
              <AppEmptyState
                v-else
                icon="mdi-image-off-outline"
                title="原页图尚未生成"
                description="页面处理完成后可查看原图。"
              />
            </section>
            <section class="job-pages__pane">
              <h3 class="job-pages__pane-title">解析内容</h3>
              <div
                v-if="pagePreview.html"
                class="job-pages__html"
                v-html="pagePreview.html"
              />
              <AppEmptyState
                v-else
                icon="mdi-text-box-remove-outline"
                title="该页没有文字内容"
                description="可能是空白页，或识别结果为空。"
              />
            </section>
          </div>
        </AppPanel>
      </div>

      <div
        v-else-if="tab === 'report'"
        id="job-panel-report"
        role="tabpanel"
        aria-labelledby="job-tab-report"
        tabindex="0"
      >
        <AppPanel title="转换报告" subtitle="包含每页状态、引擎与统计信息">
          <template #actions>
            <v-btn size="small" variant="text" prepend-icon="mdi-refresh" @click="loadReport">
              刷新
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              prepend-icon="mdi-download"
              :href="reportUrl(job.id)"
            >
              下载 JSON
            </v-btn>
          </template>

          <AppEmptyState
            v-if="isActive"
            icon="mdi-file-document-clock-outline"
            title="转换完成后生成报告"
            description="任务仍在进行，稍后刷新即可查看每页状态。"
          />
          <div v-else-if="reportLoading" class="job-detail__loading" aria-live="polite">
            <v-progress-linear indeterminate color="primary" />
          </div>
          <div v-else-if="reportError" class="job-detail__notice">
            <p>{{ reportError }}</p>
            <v-btn variant="outlined" size="small" @click="loadReport">重试</v-btn>
          </div>
          <AppCodeBlock
            v-else-if="reportText"
            :code="reportText"
            filename="output.report.json"
            :max-height="520"
          />
          <AppEmptyState
            v-else
            icon="mdi-file-question-outline"
            title="暂无报告"
            description="任务可能没有生成报告，检查日志了解详情。"
          />
        </AppPanel>
      </div>

      <div v-else id="job-panel-log" role="tabpanel" aria-labelledby="job-tab-log" tabindex="0">
        <AppPanel title="转换日志" subtitle="每 2 秒刷新，最多显示最后 500 行">
          <template #actions>
            <v-btn
              size="small"
              variant="text"
              :prepend-icon="logPaused ? 'mdi-play' : 'mdi-pause'"
              @click="togglePause"
            >
              {{ logPaused ? '继续' : '暂停' }}
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              prepend-icon="mdi-refresh"
              @click="loadLog()"
            >
              刷新
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              prepend-icon="mdi-download"
              :href="logUrl(job.id)"
            >
              下载
            </v-btn>
          </template>

          <div v-if="logError" class="job-detail__notice">
            <p>{{ logError }}</p>
            <v-btn variant="outlined" size="small" @click="loadLog()">重试</v-btn>
          </div>
          <div v-else class="job-log">
            <pre ref="logBox" class="job-log__pre">{{ logText || '暂无日志' }}</pre>
          </div>
          <div class="job-log__foot">
            <v-switch
              v-model="autoScroll"
              label="自动滚动到底部"
              density="compact"
              hide-details
            />
            <span v-if="logPaused" class="job-log__paused">已暂停自动刷新</span>
            <span v-else-if="logLoading" class="job-log__paused">正在刷新…</span>
          </div>
        </AppPanel>
      </div>
    </template>

    <AppConfirmDialog
      v-model="confirmOpen"
      :title="confirmTitle"
      :message="confirmMessage"
      :confirm-text="confirmText"
      :danger="confirmAction === 'delete'"
      :loading="confirmLoading"
      @confirm="runConfirm"
    />

    <v-dialog v-model="retryOpen" max-width="520">
      <v-card>
        <v-card-title>重试任务</v-card-title>
        <v-card-text>
          <v-text-field
            v-model="retrySkip"
            label="跳过识别的页"
            placeholder="如 1,2,15"
            hint="不识别，直接以图片写入"
            persistent-hint
          />
          <v-text-field
            v-model="retryDrop"
            label="删除的页"
            placeholder="如 3,4"
            hint="不会出现在 EPUB 中"
            persistent-hint
            class="mt-3"
          />
          <div class="retry-test">
            <v-checkbox
              :model-value="retryMaxPages > 0"
              label="先指定页数进行测试"
              hide-details
              density="compact"
              @update:model-value="onRetryTestMode"
            />
            <v-text-field
              v-if="retryMaxPages > 0"
              :model-value="retryMaxPages"
              type="number"
              min="1"
              label="测试页数"
              @update:model-value="onRetryTestPages"
            />
          </div>
          <div class="retry-test">
            <v-checkbox
              :model-value="retryFormula"
              label="开启公式识别"
              hide-details
              density="compact"
              @update:model-value="retryFormula = Boolean($event)"
            />
          </div>
          <p class="mt-3">修改页码或公式识别设置后会重新处理受影响的页面。</p>
        </v-card-text>
        <v-card-actions>
          <v-spacer />
          <v-btn variant="text" :disabled="retryLoading" @click="retryOpen = false">
            取消
          </v-btn>
          <v-btn color="primary" variant="flat" :loading="retryLoading" @click="retry">
            开始重试
          </v-btn>
        </v-card-actions>
      </v-card>
    </v-dialog>
  </AppPage>
</template>

<style scoped>
.retry-test {
  display: flex;
  align-items: center;
  gap: var(--at-space-4);
  margin-top: var(--at-space-3);
}

.retry-test :deep(.v-input) {
  max-width: 200px;
}

.job-tabs {
  background: var(--at-bg-surface);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-lg);
  padding: 0 var(--at-space-2);
}

.job-detail__error {
  font-size: var(--at-font-md);
  color: var(--at-text-danger);
  overflow-wrap: anywhere;
}

.job-detail__hint {
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
}

.job-detail__list {
  margin: 0;
  padding-left: var(--at-space-5);
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
  display: flex;
  flex-direction: column;
  gap: var(--at-space-1);
}

.job-detail__chips {
  display: flex;
  flex-wrap: wrap;
  gap: var(--at-space-2);
  margin-top: var(--at-space-2);
}

.job-detail__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--at-space-4);
  align-items: start;
}

.job-detail__rows {
  margin: 0;
  display: flex;
  flex-direction: column;
}

.job-detail__row {
  display: grid;
  grid-template-columns: 96px minmax(0, 1fr);
  gap: var(--at-space-3);
  padding: var(--at-space-2) 0;
  border-bottom: 1px solid var(--at-border-soft);
  font-size: var(--at-font-md);
}

.job-detail__row:last-child {
  border-bottom: 0;
}

.job-detail__row dt {
  color: var(--at-text-secondary);
}

.job-detail__row dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.job-detail__output {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  flex-wrap: wrap;
}

.job-detail__notice {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--at-space-2);
  padding: var(--at-space-4);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-bg-soft);
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
  overflow-wrap: anywhere;
}

.job-detail__loading {
  padding: var(--at-space-4) 0;
}

.job-pages__toolbar {
  display: flex;
  align-items: center;
  gap: var(--at-space-1);
  flex-wrap: wrap;
  padding-bottom: var(--at-space-3);
  border-bottom: 1px solid var(--at-border-soft);
  margin-bottom: var(--at-space-4);
}

.job-pages__input {
  max-width: 88px;
}

.job-pages__total {
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
  font-variant-numeric: tabular-nums;
}

.job-pages__meta {
  margin-left: auto;
  font-size: var(--at-font-sm);
  color: var(--at-text-tertiary);
}

.job-pages__loading {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
  padding: var(--at-space-4) 0;
}

.job-pages__notice {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: var(--at-space-2);
  padding: var(--at-space-4);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-tint-peach);
  font-size: var(--at-font-md);
  color: var(--at-text-warning);
}

.job-pages__grid {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: var(--at-space-4);
  align-items: start;
}

.job-pages__pane {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
  min-width: 0;
}

.job-pages__pane-title {
  font-size: var(--at-font-md);
  font-weight: 600;
  color: var(--at-text-secondary);
}

.job-pages__image {
  width: 100%;
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-bg-soft);
}

.job-pages__html {
  padding: var(--at-space-3);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-bg-surface);
  font-size: var(--at-font-md);
  line-height: var(--at-line-normal);
  max-height: 640px;
  overflow: auto;
}

.job-pages__html :deep(img) {
  max-width: 100%;
  height: auto;
}

.job-pages__html :deep(table) {
  width: 100%;
  border-collapse: collapse;
}

.job-pages__html :deep(td),
.job-pages__html :deep(th) {
  border: 1px solid var(--at-border);
  padding: var(--at-space-1) var(--at-space-2);
}

.job-log {
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-bg-soft);
}

.job-log__pre {
  margin: 0;
  padding: var(--at-space-4);
  max-height: 480px;
  overflow: auto;
  font-family: var(--at-font-mono);
  font-size: var(--at-font-sm);
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.job-log__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  margin-top: var(--at-space-2);
}

.job-log__paused {
  font-size: var(--at-font-sm);
  color: var(--at-text-tertiary);
}

@media (max-width: 959px) {
  .job-detail__grid,
  .job-pages__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
