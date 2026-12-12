<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'

import AppConfirmDialog from '@/components/base/AppConfirmDialog.vue'
import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppErrorState from '@/components/base/AppErrorState.vue'
import AppPage from '@/components/base/AppPage.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import AppStatusTag from '@/components/base/AppStatusTag.vue'
import { errorMessage } from '@/api/client'
import { cancelModelDownload, getModelDownload, runCleanup, startModelDownload } from '@/api/system'
import type {
  CleanupResult,
  DownloadTask,
  EngineName,
  MirrorName,
  ModelItem,
  SettingsUpdate,
} from '@/api/types'
import { engineOptions } from '@/composables/useEngine'
import type { StatusSemantic } from '@/composables/useJobStatus'
import {
  ENGINE_LABELS,
  MIRROR_LABELS,
  formatBytes,
  formatNumber,
} from '@/composables/useFormat'
import { useSystemStore } from '@/stores/system'
import { useToastStore } from '@/stores/toast'

type RemoteProvider = 'openai' | 'deepseek-ocr'
type Purpose = 'text_recognition' | 'rich_layout_recognition'

interface SettingsForm {
  default_engine: EngineName
  allow_remote: boolean
  openai: {
    base_url: string
    model: string
    api_key: string
    concurrency: number
    timeout_sec: number
  }
  deepseek: {
    base_url: string
    api_key: string
    purpose: Purpose
  }
  mirror: MirrorName
  mirror_url: string
  auto_download: boolean
  cleanup_hour: number
}

const ENGINE_KEYS: EngineName[] = [
  'docling',
  'mineru',
  'paddleocr',
  'paddleocr-structure',
  'openai',
  'deepseek-ocr',
]

const ENGINE_NOTES: Record<string, string> = {
  docling: '本地引擎，支持扫描件版面与表格',
  mineru: '本地引擎，适合复杂版面',
  paddleocr: '本地引擎，只做文字识别，速度快',
  'paddleocr-structure': '本地引擎，还原版面、表格与标题',
  openai: '远程接口，需要配置地址、模型与 API Key',
  'deepseek-ocr': '远程接口，需要配置 API Key',
}

const PURPOSE_ITEMS = [
  { title: '文字识别', value: 'text_recognition' },
  { title: '复杂版面识别', value: 'rich_layout_recognition' },
]

const CLEANUP_HOUR_ITEMS = Array.from({ length: 24 }, (_, hour) => ({
  title: `${String(hour).padStart(2, '0')}:00`,
  value: hour,
}))

const system = useSystemStore()
const toast = useToastStore()

const tab = ref<'status' | 'settings'>('status')

const form = reactive<SettingsForm>({
  default_engine: 'auto',
  allow_remote: false,
  openai: {
    base_url: '',
    model: '',
    api_key: '',
    concurrency: 2,
    timeout_sec: 120,
  },
  deepseek: {
    base_url: 'https://api.deepseek.com',
    api_key: '',
    purpose: 'text_recognition',
  },
  mirror: 'auto',
  mirror_url: '',
  auto_download: true,
  cleanup_hour: 0,
})

const saveError = ref<string | null>(null)
const testing = ref<RemoteProvider | null>(null)
const testResults = reactive<Record<RemoteProvider, string>>({
  openai: '',
  'deepseek-ocr': '',
})
const clearProvider = ref<RemoteProvider | null>(null)
const clearing = ref(false)
const cleaning = ref(false)
const cleanupResult = ref<CleanupResult | null>(null)

const download = ref<DownloadTask | null>(null)
const startingModel = ref<string | null>(null)
const canceling = ref(false)
let pollTimer: number | null = null

const models = computed(() => system.models)
const downloading = computed(() => download.value?.status === 'running')
const downloadLabel = computed(() => {
  if (!download.value) {
    return ''
  }
  return download.value.models
    .map((id) => models.value?.items.find((item) => item.id === id)?.label ?? id)
    .join('、')
})
const downloadStatus = computed<StatusSemantic>(() => {
  switch (download.value?.status) {
    case 'completed':
      return 'success'
    case 'failed':
      return 'danger'
    case 'canceled':
      return 'warning'
    default:
      return 'info'
  }
})
const downloadStatusLabel = computed(() => {
  switch (download.value?.status) {
    case 'completed':
      return '已完成'
    case 'failed':
      return '失败'
    case 'canceled':
      return '已取消'
    default:
      return '下载中'
  }
})

const capabilities = computed(() => system.capabilities)
const settings = computed(() => system.settings)

const engineItems = computed(() =>
  engineOptions(system.capabilities).map((item) => ({
    title: item.title,
    value: item.value,
    subtitle: item.hint,
    props: { disabled: item.disabled },
  })),
)

const mirrorItems = (Object.keys(MIRROR_LABELS) as MirrorName[]).map((value) => ({
  title: MIRROR_LABELS[value],
  value,
}))

const diskPercent = computed(() => {
  const disk = capabilities.value?.data_dir.disk
  if (!disk || disk.total <= 0) {
    return 0
  }
  return Math.min(100, Math.round((disk.used / disk.total) * 100))
})

const platformRows = computed(() => {
  const platform = capabilities.value?.platform
  if (!platform) {
    return []
  }
  return [
    { label: '系统', value: `${platform.system} · ${platform.machine}` },
    { label: 'CPU', value: `${formatNumber(platform.cpu_count)} 核` },
    {
      label: '内存',
      value: `${formatBytes(platform.memory_available)} 可用 / ${formatBytes(platform.memory_total)}`,
    },
    { label: 'GPU', value: platform.gpu ? '已检测到' : '未检测到' },
  ]
})

const clearOpen = computed({
  get: () => clearProvider.value !== null,
  set: (value: boolean) => {
    if (!value) {
      clearProvider.value = null
    }
  },
})
const clearTitle = computed(() =>
  clearProvider.value === 'deepseek-ocr' ? '清除 DeepSeek OCR API Key' : '清除 OpenAI API Key',
)

watch(
  () => system.settings,
  (value) => {
    if (!value) {
      return
    }
    form.default_engine = value.default_engine
    form.allow_remote = value.allow_remote
    form.openai.base_url = value.openai.base_url
    form.openai.model = value.openai.model
    form.openai.api_key = ''
    form.openai.concurrency = value.openai.concurrency
    form.openai.timeout_sec = value.openai.timeout_sec
    form.deepseek.base_url = value.deepseek_ocr.base_url
    form.deepseek.api_key = ''
    form.deepseek.purpose = value.deepseek_ocr.purpose
    form.mirror = value.mirror
    form.mirror_url = value.mirror_url
    form.auto_download = value.auto_download
    form.cleanup_hour = value.cleanup_hour
    saveError.value = null
  },
  { immediate: true },
)

onMounted(() => {
  if (!system.capabilities || !system.settings) {
    void system.load()
  }
})

function toInt(value: unknown, fallback: number): number {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? Math.trunc(parsed) : fallback
}

function onConcurrency(value: unknown): void {
  form.openai.concurrency = toInt(value, form.openai.concurrency)
}

function onTimeout(value: unknown): void {
  form.openai.timeout_sec = toInt(value, form.openai.timeout_sec)
}

function buildPayload(): SettingsUpdate {
  const payload: SettingsUpdate = {
    default_engine: form.default_engine,
    allow_remote: form.allow_remote,
    mirror: form.mirror,
    mirror_url: form.mirror_url,
    auto_download: form.auto_download,
    cleanup_hour: form.cleanup_hour,
    openai: {
      base_url: form.openai.base_url,
      model: form.openai.model,
      concurrency: form.openai.concurrency,
      timeout_sec: form.openai.timeout_sec,
    },
    deepseek_ocr: {
      base_url: form.deepseek.base_url,
      purpose: form.deepseek.purpose,
    },
  }
  if (form.openai.api_key.trim()) {
    payload.openai!.api_key = form.openai.api_key.trim()
  }
  if (form.deepseek.api_key.trim()) {
    payload.deepseek_ocr!.api_key = form.deepseek.api_key.trim()
  }
  return payload
}

async function save(): Promise<void> {
  saveError.value = null
  try {
    await system.save(buildPayload())
    toast.success('设置已保存')
  } catch (error) {
    saveError.value = errorMessage(error)
    toast.error(saveError.value)
  }
}

async function testProvider(provider: RemoteProvider): Promise<void> {
  testing.value = provider
  testResults[provider] = ''
  try {
    const result = await system.runRemoteTest(provider)
    testResults[provider] = `连接正常，用时 ${result.elapsed_ms} ms`
  } catch (error) {
    testResults[provider] = `连接失败：${errorMessage(error)}`
  } finally {
    testing.value = null
  }
}

function askClear(provider: RemoteProvider): void {
  clearProvider.value = provider
}

async function confirmClear(): Promise<void> {
  const provider = clearProvider.value
  if (!provider) {
    return
  }
  clearing.value = true
  try {
    await system.save(
      provider === 'openai'
        ? { openai: { clear_api_key: true } }
        : { deepseek_ocr: { clear_api_key: true } },
    )
    toast.success('API Key 已清除')
    clearProvider.value = null
  } catch (error) {
    toast.error(errorMessage(error))
  } finally {
    clearing.value = false
  }
}

function stopPolling(): void {
  if (pollTimer !== null) {
    window.clearInterval(pollTimer)
    pollTimer = null
  }
}

async function pollDownload(): Promise<void> {
  const current = download.value
  if (!current || current.status !== 'running') {
    stopPolling()
    return
  }
  try {
    const next = await getModelDownload(current.id)
    download.value = next
    if (next.status !== 'running') {
      stopPolling()
      await system.refreshModels()
    }
  } catch {
    stopPolling()
  }
}

function startPolling(): void {
  if (pollTimer !== null) {
    return
  }
  pollTimer = window.setInterval(() => {
    void pollDownload()
  }, 1000)
}

async function startDownload(item: ModelItem): Promise<void> {
  startingModel.value = item.id
  try {
    download.value = await startModelDownload({
      models: [item.id],
      mirror: settings.value?.mirror ?? 'auto',
      mirror_url: settings.value?.mirror_url ?? '',
    })
    startPolling()
    toast.success(`已开始下载 ${item.label}`)
  } catch (error) {
    toast.error(errorMessage(error))
  } finally {
    startingModel.value = null
  }
}

async function cancelDownload(): Promise<void> {
  if (!download.value) {
    return
  }
  canceling.value = true
  try {
    download.value = await cancelModelDownload(download.value.id)
    stopPolling()
    await system.refreshModels()
    toast.success('下载已取消')
  } catch (error) {
    toast.error(errorMessage(error))
  } finally {
    canceling.value = false
  }
}

async function cleanupNow(): Promise<void> {
  cleaning.value = true
  cleanupResult.value = null
  try {
    cleanupResult.value = await runCleanup()
    toast.success('清理完成')
  } catch (error) {
    toast.error(errorMessage(error))
  } finally {
    cleaning.value = false
  }
}

watch(
  () => system.models?.download ?? null,
  (value) => {
    if (!value) {
      return
    }
    download.value = value
    if (value.status === 'running') {
      startPolling()
    }
  },
  { immediate: true },
)

onBeforeUnmount(stopPolling)
</script>

<template>
  <AppPage
    title="系统"
    description="查看运行环境与引擎状态，配置远程接口、模型镜像与默认参数。"
  >
    <template #actions>
      <v-btn
        variant="outlined"
        prepend-icon="mdi-refresh"
        :loading="system.loading"
        @click="system.load(true)"
      >
        刷新状态
      </v-btn>
    </template>

    <div class="system-tabs at-tabbar" role="tablist">
      <button
        type="button"
        class="at-tab"
        :class="{ 'at-tab--active': tab === 'status' }"
        id="system-tab-status"
        role="tab"
        :aria-selected="tab === 'status'"
        aria-controls="system-panel-status"
        @click="tab = 'status'"
      >
        状态
      </button>
      <button
        type="button"
        class="at-tab"
        :class="{ 'at-tab--active': tab === 'settings' }"
        id="system-tab-settings"
        role="tab"
        :aria-selected="tab === 'settings'"
        aria-controls="system-panel-settings"
        @click="tab = 'settings'"
      >
        设置
      </button>
    </div>

    <AppErrorState
      v-if="!capabilities && system.error"
      title="无法读取系统状态"
      :message="system.error"
      @retry="system.load(true)"
    />

    <div
      v-else-if="tab === 'status' && capabilities"
      id="system-panel-status"
      class="at-stack"
      role="tabpanel"
      aria-labelledby="system-tab-status"
      tabindex="0"
    >
      <div class="at-stat-grid">
        <div class="at-stat">
          <p class="at-stat__label">版本</p>
          <p class="at-stat__value">{{ capabilities.version }}</p>
        </div>
        <div class="at-stat">
          <p class="at-stat__label">队列等待</p>
          <p class="at-stat__value">{{ formatNumber(capabilities.queue.pending) }}</p>
        </div>
        <div class="at-stat">
          <p class="at-stat__label">运行中</p>
          <p class="at-stat__value">{{ capabilities.queue.running ? '1' : '0' }}</p>
        </div>
        <div class="at-stat">
          <p class="at-stat__label">数据盘可用</p>
          <p class="at-stat__value">{{ formatBytes(capabilities.data_dir.disk.free) }}</p>
        </div>
      </div>

      <div class="system__grid">
        <AppPanel title="运行环境">
          <dl class="system__rows">
            <div v-for="row in platformRows" :key="row.label" class="system__row">
              <dt>{{ row.label }}</dt>
              <dd>{{ row.value }}</dd>
            </div>
          </dl>
        </AppPanel>

        <AppPanel title="引擎状态" subtitle="选择引擎前先确认是否可用">
          <ul class="system__engines">
            <li v-for="engine in ENGINE_KEYS" :key="engine" class="system__engine">
              <div class="system__engine-main">
                <span class="system__engine-name">{{ ENGINE_LABELS[engine] }}</span>
                <span class="system__engine-note">{{ ENGINE_NOTES[engine] }}</span>
              </div>
              <AppStatusTag
                :status="capabilities.engines[engine] ? 'success' : 'neutral'"
                :label="capabilities.engines[engine] ? '可用' : '不可用'"
              />
            </li>
          </ul>
        </AppPanel>
      </div>

      <AppPanel title="模型目录" subtitle="本地引擎的模型缓存位置">
        <dl class="system__rows">
          <div class="system__row">
            <dt>路径</dt>
            <dd class="at-mono">{{ capabilities.model_dir.path }}</dd>
          </div>
          <div class="system__row">
            <dt>状态</dt>
            <dd class="system__tags">
              <AppStatusTag
                :status="capabilities.model_dir.exists ? 'success' : 'warning'"
                :label="capabilities.model_dir.exists ? '目录已创建' : '目录未创建'"
              />
              <AppStatusTag
                :status="capabilities.model_dir.writable ? 'success' : 'danger'"
                :label="capabilities.model_dir.writable ? '可写' : '不可写'"
              />
            </dd>
          </div>
        </dl>
        <p class="system__note">模型清单与下载见下方“模型”区块；目录需要可写才能下载。</p>
      </AppPanel>

      <AppPanel title="数据目录" subtitle="任务、上传会话与日志的存放位置">
        <dl class="system__rows">
          <div class="system__row">
            <dt>路径</dt>
            <dd class="at-mono">{{ capabilities.data_dir.path }}</dd>
          </div>
          <div class="system__row">
            <dt>磁盘</dt>
            <dd>
              {{ formatBytes(capabilities.data_dir.disk.used) }} 已用 ·
              {{ formatBytes(capabilities.data_dir.disk.free) }} 可用 ·
              共 {{ formatBytes(capabilities.data_dir.disk.total) }}
            </dd>
          </div>
        </dl>
        <v-progress-linear
          :model-value="diskPercent"
          height="8"
          rounded
          color="primary"
          bg-color="surface-variant"
          class="system__disk"
        />
        <p v-if="capabilities.data_dir.low_space" class="system__warning">
          磁盘可用空间不足，转换任务可能失败。请清理旧任务或扩容。
        </p>
      </AppPanel>

      <AppPanel title="远程接口">
        <dl class="system__rows">
          <div class="system__row">
            <dt>OpenAI 兼容接口</dt>
            <dd>
              <AppStatusTag
                :status="capabilities.remote.openai_configured ? 'success' : 'neutral'"
                :label="capabilities.remote.openai_configured ? '已配置' : '未配置'"
              />
            </dd>
          </div>
          <div class="system__row">
            <dt>DeepSeek OCR</dt>
            <dd>
              <AppStatusTag
                :status="capabilities.remote.deepseek_ocr_configured ? 'success' : 'neutral'"
                :label="capabilities.remote.deepseek_ocr_configured ? '已配置' : '未配置'"
              />
            </dd>
          </div>
          <div class="system__row">
            <dt>队列上限</dt>
            <dd>{{ formatNumber(capabilities.queue.limit) }} 个任务</dd>
          </div>
        </dl>
        <p v-if="capabilities.queue.running" class="system__note">
          当前运行任务：
          <router-link class="system__link" :to="`/jobs/${capabilities.queue.running}`">
            {{ capabilities.queue.running }}
          </router-link>
        </p>
      </AppPanel>

      <AppPanel title="模型" subtitle="按引擎查看模型状态；下载使用当前镜像设置">
        <template #actions>
          <v-btn
            size="small"
            variant="text"
            :loading="system.loading"
            @click="system.load(true)"
          >
            刷新
          </v-btn>
        </template>

        <div v-if="download" class="system-download">
          <div class="system-download__head">
            <span class="system__engine-name">{{ downloadLabel }}</span>
            <AppStatusTag :status="downloadStatus" :label="downloadStatusLabel" />
          </div>
          <v-progress-linear
            :model-value="download.percent"
            height="8"
            rounded
            color="primary"
          />
          <p class="system-form__hint">
            {{ formatBytes(download.done_bytes) }} / {{ formatBytes(download.total_bytes) }}
            · {{ download.percent }}% · {{ formatBytes(download.speed_bytes) }}/s
            <span v-if="download.current_file"> · {{ download.current_file }}</span>
          </p>
          <p v-if="download.error" class="system-form__error">{{ download.error }}</p>
          <v-btn
            v-if="download.status === 'running'"
            size="small"
            variant="outlined"
            :loading="canceling"
            @click="cancelDownload"
          >
            取消下载
          </v-btn>
        </div>

        <p class="system__note">
          当前镜像：{{ MIRROR_LABELS[models?.mirror ?? 'auto'] }}；可在设置页修改镜像或自定义地址。
        </p>

        <ul class="system__engines">
          <li v-for="item in models?.items ?? []" :key="item.id" class="system__engine">
            <div class="system__engine-main">
              <span class="system__engine-name">{{ item.label }}</span>
              <span class="system__engine-note">
                {{ ENGINE_LABELS[item.engine] ?? item.engine }} · {{ formatBytes(item.size) }} ·
                {{ item.license }}
              </span>
            </div>
            <div class="system__download-actions">
              <AppStatusTag
                :status="item.installed ? 'success' : 'neutral'"
                :label="item.installed ? '已安装' : '未安装'"
              />
              <v-btn
                size="small"
                variant="tonal"
                :disabled="item.installed || downloading"
                :loading="startingModel === item.id"
                @click="startDownload(item)"
              >
                下载
              </v-btn>
            </div>
          </li>
        </ul>
      </AppPanel>
    </div>

    <template v-else-if="tab === 'settings'">
      <AppEmptyState
        v-if="!settings"
        icon="mdi-cog-outline"
        title="设置尚未加载"
        description="刷新系统状态后会读取 settings.json。"
      >
        <v-btn color="primary" rounded="lg" :loading="system.loading" @click="system.load(true)">
          重新加载
        </v-btn>
      </AppEmptyState>

      <div
        v-else
        id="system-panel-settings"
        class="at-stack"
        role="tabpanel"
        aria-labelledby="system-tab-settings"
        tabindex="0"
      >
        <AppPanel title="默认引擎与隐私" subtitle="新任务默认使用这些设置">
          <div class="system-form__grid">
            <v-select
              v-model="form.default_engine"
              :items="engineItems"
              item-title="title"
              item-value="value"
              label="默认引擎"
              :disabled="system.saving"
            />
            <div class="system-form__switch">
              <v-switch
                v-model="form.allow_remote"
                label="允许把页面图发送到远程接口"
                density="compact"
                hide-details
                :disabled="system.saving"
              />
            </div>
          </div>
        </AppPanel>

        <AppPanel
          title="OpenAI 兼容接口"
          subtitle="API Key 只写不显示，留空表示不修改"
        >
          <template #actions>
            <v-btn
              size="small"
              variant="text"
              :loading="testing === 'openai'"
              :disabled="!settings.openai.api_key_configured"
              @click="testProvider('openai')"
            >
              测试连接
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              color="error"
              :disabled="!settings.openai.api_key_configured || system.saving"
              @click="askClear('openai')"
            >
              清除 Key
            </v-btn>
          </template>
          <div class="system-form__grid">
            <v-text-field
              v-model="form.openai.base_url"
              label="Base URL"
              placeholder="https://api.example.com/v1"
              :disabled="system.saving"
              class="system-form__full"
            />
            <v-text-field
              v-model="form.openai.model"
              label="模型名称"
              placeholder="gpt-4o-mini"
              :disabled="system.saving"
            />
            <v-text-field
              :model-value="form.openai.api_key"
              type="password"
              label="API Key"
              placeholder="留空表示不修改"
              autocomplete="new-password"
              :disabled="system.saving"
              @update:model-value="form.openai.api_key = $event"
            />
            <v-text-field
              :model-value="form.openai.concurrency"
              type="number"
              min="2"
              max="4"
              label="并发数"
              :disabled="system.saving"
              @update:model-value="onConcurrency"
            />
            <v-text-field
              :model-value="form.openai.timeout_sec"
              type="number"
              min="10"
              max="600"
              label="超时（秒）"
              :disabled="system.saving"
              @update:model-value="onTimeout"
            />
          </div>
          <p class="system-form__hint">
            {{ settings.openai.api_key_configured ? 'API Key 已配置。' : '尚未配置 API Key。' }}
          </p>
          <p v-if="testResults.openai" class="system-form__result" role="status">
            {{ testResults.openai }}
          </p>
        </AppPanel>

        <AppPanel title="DeepSeek OCR" subtitle="API Key 只写不显示，留空表示不修改">
          <template #actions>
            <v-btn
              size="small"
              variant="text"
              :loading="testing === 'deepseek-ocr'"
              :disabled="!settings.deepseek_ocr.api_key_configured"
              @click="testProvider('deepseek-ocr')"
            >
              测试连接
            </v-btn>
            <v-btn
              size="small"
              variant="text"
              color="error"
              :disabled="!settings.deepseek_ocr.api_key_configured || system.saving"
              @click="askClear('deepseek-ocr')"
            >
              清除 Key
            </v-btn>
          </template>
          <div class="system-form__grid">
            <v-text-field
              v-model="form.deepseek.base_url"
              label="Base URL"
              :disabled="system.saving"
            />
            <v-text-field
              :model-value="form.deepseek.api_key"
              type="password"
              label="API Key"
              placeholder="留空表示不修改"
              autocomplete="new-password"
              :disabled="system.saving"
              @update:model-value="form.deepseek.api_key = $event"
            />
            <v-select
              v-model="form.deepseek.purpose"
              :items="PURPOSE_ITEMS"
              item-title="title"
              item-value="value"
              label="识别用途"
              :disabled="system.saving"
            />
          </div>
          <p class="system-form__hint">
            {{
              settings.deepseek_ocr.api_key_configured
                ? 'API Key 已配置。'
                : '尚未配置 API Key。'
            }}
          </p>
          <p v-if="testResults['deepseek-ocr']" class="system-form__result" role="status">
            {{ testResults['deepseek-ocr'] }}
          </p>
        </AppPanel>

        <AppPanel title="模型镜像" subtitle="下载模型时使用这里保存的镜像设置">
          <div class="system-form__grid">
            <v-select
              v-model="form.mirror"
              :items="mirrorItems"
              item-title="title"
              item-value="value"
              label="镜像源"
              :disabled="system.saving"
            />
            <v-text-field
              v-if="form.mirror === 'custom'"
              v-model="form.mirror_url"
              label="自定义镜像地址"
              placeholder="https://mirror.example.com/models"
              :disabled="system.saving"
            />
            <div class="system-form__switch">
              <v-switch
                v-model="form.auto_download"
                label="任务开始时自动下载缺失模型"
                density="compact"
                hide-details
                :disabled="system.saving"
              />
            </div>
          </div>
        </AppPanel>

        <AppPanel title="存储清理" subtitle="每天在指定小时自动清理过期任务与上传会话">
          <div class="system-form__grid">
            <v-select
              v-model="form.cleanup_hour"
              :items="CLEANUP_HOUR_ITEMS"
              item-title="title"
              item-value="value"
              label="每天执行小时"
              :disabled="system.saving"
            />
            <div class="system-form__switch">
              <v-btn
                variant="tonal"
                prepend-icon="mdi-broom"
                :loading="cleaning"
                :disabled="system.saving"
                @click="cleanupNow"
              >
                立即清理
              </v-btn>
              <p class="system-form__hint">24 小时制，默认 00:00。保存设置后按新的小时执行。</p>
            </div>
          </div>
          <p v-if="cleanupResult" class="system-form__result" role="status">
            已删除任务 {{ cleanupResult.jobs }} 个、上传会话 {{ cleanupResult.uploads }} 个、工具任务
            {{ cleanupResult.tools }} 个。
          </p>
        </AppPanel>

        <AppPanel v-if="saveError" title="保存失败">
          <p class="system-form__error">{{ saveError }}</p>
        </AppPanel>

        <div class="system-form__save">
          <v-btn variant="text" :disabled="system.saving" @click="system.load(true)">
            放弃修改
          </v-btn>
          <v-btn
            color="primary"
            rounded="lg"
            size="large"
            :loading="system.saving"
            @click="save"
          >
            保存设置
          </v-btn>
        </div>
      </div>
    </template>

    <AppConfirmDialog
      v-model="clearOpen"
      :title="clearTitle"
      message="清除后依赖该接口的任务会失败，需要重新填写 API Key。"
      confirm-text="清除 Key"
      danger
      :loading="clearing"
      @confirm="confirmClear"
    />
  </AppPage>
</template>

<style scoped>
.system-tabs {
  background: var(--at-bg-surface);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-lg);
  padding: 0 var(--at-space-2);
}

.system__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--at-space-4);
  align-items: start;
}

.system__rows {
  margin: 0;
  display: flex;
  flex-direction: column;
}

.system__row {
  display: grid;
  grid-template-columns: 120px minmax(0, 1fr);
  gap: var(--at-space-3);
  padding: var(--at-space-2) 0;
  border-bottom: 1px solid var(--at-border-soft);
  font-size: var(--at-font-md);
}

.system__row:last-child {
  border-bottom: 0;
}

.system__row dt {
  color: var(--at-text-secondary);
}

.system__row dd {
  margin: 0;
  overflow-wrap: anywhere;
}

.system__tags {
  display: flex;
  gap: var(--at-space-2);
  flex-wrap: wrap;
}

.system__engines {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
}

.system__engine {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  padding: var(--at-space-2) 0;
  border-bottom: 1px solid var(--at-border-soft);
}

.system__engine:last-child {
  border-bottom: 0;
}

.system__engine-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.system__engine-name {
  font-size: var(--at-font-md);
  font-weight: 600;
}

.system__engine-note {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.system__note {
  margin-top: var(--at-space-3);
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.system-download {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
  padding: var(--at-space-3);
  margin-bottom: var(--at-space-3);
  border: 1px solid var(--at-border-soft);
  border-radius: var(--at-radius-lg);
  background: var(--at-bg-soft);
}

.system-download__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
}

.system__download-actions {
  display: flex;
  align-items: center;
  gap: var(--at-space-2);
  flex-shrink: 0;
}

.system__warning {
  margin-top: var(--at-space-2);
  font-size: var(--at-font-md);
  color: var(--at-text-warning);
}

.system__disk {
  margin-top: var(--at-space-3);
}

.system__link {
  color: var(--at-color-info);
  overflow-wrap: anywhere;
}

.system-form__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--at-space-3) var(--at-space-4);
}

.system-form__full {
  grid-column: 1 / -1;
}

.system-form__switch {
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.system-form__hint {
  margin-top: var(--at-space-2);
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.system-form__result {
  margin-top: var(--at-space-1);
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
  overflow-wrap: anywhere;
}

.system-form__error {
  font-size: var(--at-font-md);
  color: var(--at-text-danger);
  overflow-wrap: anywhere;
}

.system-form__save {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--at-space-3);
}

@media (max-width: 959px) {
  .system__grid,
  .system-form__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
