<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppPage from '@/components/base/AppPage.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import AppStatusTag from '@/components/base/AppStatusTag.vue'
import AppTable, { type TableColumn } from '@/components/base/AppTable.vue'
import ToolPicker from '@/components/business/ToolPicker.vue'
import {
  TOOL_CATALOG,
  type ToolCategory,
  type ToolDefinition,
} from '@/components/business/toolCatalog'
import { errorMessage } from '@/api/client'
import { listToolTasks, listTools, toolDownloadUrl } from '@/api/tools'
import type { ToolSpec, ToolTask } from '@/api/types'
import { formatDateTime } from '@/composables/useFormat'
import { isToolActive, toolStatusMeta } from '@/composables/useToolStatus'
import { usePolling } from '@/composables/usePolling'
import { useToastStore } from '@/stores/toast'

const router = useRouter()
const toast = useToastStore()

const search = ref('')
const selected = ref<string | null>('convert-epub')
const definitions = ref<ToolDefinition[]>([])
const toolsLoading = ref(true)
const toolsError = ref<string | null>(null)

const tasks = ref<ToolTask[]>([])
const tasksLoading = ref(true)
const tasksError = ref<string | null>(null)

const columns: TableColumn[] = [
  { key: 'name', label: '工具', minWidth: 150 },
  { key: 'status', label: '状态', minWidth: 96 },
  { key: 'progress', label: '进度', minWidth: 130 },
  { key: 'files', label: '文件', minWidth: 200 },
  { key: 'created_at', label: '创建时间', minWidth: 170 },
]

const catalog = computed(() => definitions.value)

const filtered = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  if (!keyword) {
    return catalog.value
  }
  return catalog.value.filter(
    (tool) =>
      tool.name.toLowerCase().includes(keyword) ||
      tool.description.toLowerCase().includes(keyword),
  )
})

const availableCount = computed(() => catalog.value.filter((tool) => tool.available).length)

const poll = usePolling(() => loadTasks(true), 3000)

onMounted(() => {
  void loadTools()
  void loadTasks()
  poll.start()
})

async function loadTools(): Promise<void> {
  toolsLoading.value = true
  toolsError.value = null
  try {
    const data = await listTools()
    definitions.value = [convertDefinition(), ...data.items.map(toDefinition)]
  } catch (error) {
    toolsError.value = errorMessage(error)
    definitions.value = TOOL_CATALOG
  } finally {
    toolsLoading.value = false
  }
}

function convertDefinition(): ToolDefinition {
  return {
    id: 'convert-epub',
    name: '转 EPUB',
    description: '扫描 PDF 转成可搜索、带目录和插图的 EPUB3。',
    category: 'convert',
    icon: 'mdi-book-open-page-variant-outline',
    available: true,
  }
}

function toDefinition(spec: ToolSpec): ToolDefinition {
  return {
    id: spec.id,
    name: spec.name,
    description: spec.description,
    category: spec.category as ToolCategory,
    icon: spec.icon,
    available: spec.input.kind === 'pdf',
    reason: spec.input.kind === 'image' ? '请通过 API 或 CLI 直接上传图片' : undefined,
  }
}

async function loadTasks(silent = false): Promise<void> {
  if (!silent) {
    tasksLoading.value = true
    tasksError.value = null
  }
  try {
    const data = await listToolTasks({ page: 1, pageSize: 10 })
    tasks.value = data.items
    tasksError.value = null
  } catch (error) {
    if (!silent) {
      tasksError.value = errorMessage(error)
    }
  } finally {
    if (!silent) {
      tasksLoading.value = false
    }
  }
}

function onSelect(tool: ToolDefinition): void {
  selected.value = tool.id
  if (!tool.available) {
    toast.show(`${tool.name}${tool.reason ? `：${tool.reason}` : '暂不可用'}`, 'info')
    return
  }
  if (tool.id === 'convert-epub') {
    void router.push('/jobs/new')
    return
  }
  void router.push({ path: '/', query: { tool: tool.id } })
}

function rowKey(row: ToolTask): string {
  return row.id
}

function download(task: ToolTask): void {
  if (task.status !== 'succeeded') {
    return
  }
  window.location.href = toolDownloadUrl(task.id)
}

function activeCount(): number {
  return tasks.value.filter((task) => isToolActive(task.status)).length
}
</script>

<template>
  <AppPage
    title="PDF 工具"
    description="合并、拆分、加密、水印与提取。选一个工具后回到工作台，上传文件即可开始。"
  >
    <template #actions>
      <v-btn color="primary" rounded="lg" prepend-icon="mdi-plus" to="/jobs/new">
        新建转换
      </v-btn>
    </template>

    <AppPanel
      title="工具目录"
      :subtitle="`共 ${catalog.length} 个工具，${availableCount} 个可用`"
    >
      <template #actions>
        <v-text-field
          v-model="search"
          class="tools__search"
          density="compact"
          variant="outlined"
          placeholder="搜索工具"
          aria-label="搜索工具"
          prepend-inner-icon="mdi-magnify"
          hide-details
          clearable
        />
      </template>

      <p v-if="toolsError" class="tools__note">工具清单加载失败：{{ toolsError }}</p>
      <div v-else-if="toolsLoading" class="tools__loading" aria-live="polite">
        <v-progress-linear indeterminate color="primary" />
      </div>
      <ToolPicker
        v-else-if="filtered.length"
        :model-value="selected"
        :tools="filtered"
        @select="onSelect"
      />
      <AppEmptyState
        v-else
        icon="mdi-magnify-close"
        title="没有匹配的工具"
        description="试试“转 EPUB”“合并”或“水印”等关键词。"
      />
    </AppPanel>

    <AppPanel
      title="工具任务"
      :subtitle="`最近 10 条，${activeCount()} 个进行中，每 3 秒刷新`"
    >
      <template #actions>
        <v-btn variant="text" prepend-icon="mdi-refresh" @click="loadTasks()">刷新</v-btn>
      </template>
      <AppTable
        :columns="columns"
        :rows="tasks"
        :row-key="rowKey"
        :loading="tasksLoading"
        :error="tasksError"
        empty-text="还没有工具任务"
        @retry="loadTasks()"
      >
        <template #cell-name="{ row }">
          <span class="tools__task-name">{{ row.name }}</span>
        </template>
        <template #cell-status="{ row }">
          <AppStatusTag
            :status="toolStatusMeta(row.status).semantic"
            :label="toolStatusMeta(row.status).label"
          />
        </template>
        <template #cell-progress="{ row }">
          <span class="at-num">
            {{ row.progress.done }} / {{ row.progress.total || '—' }} · {{ row.progress.percent.toFixed(0) }}%
          </span>
        </template>
        <template #cell-files="{ row }">
          <span class="tools__task-files" :title="row.input.files.map((file) => file.name).join('、')">
            {{ row.input.files.map((file) => file.name).join('、') }}
          </span>
        </template>
        <template #cell-created_at="{ row }">
          <span class="at-num">{{ formatDateTime(row.created_at) }}</span>
        </template>
        <template #row-actions="{ row }">
          <div class="tools__actions">
            <v-btn size="small" variant="text" :to="`/tools/tasks/${row.id}`">查看</v-btn>
            <v-btn
              v-if="row.status === 'succeeded'"
              size="small"
              variant="text"
              color="primary"
              @click="download(row)"
            >
              下载
            </v-btn>
          </div>
        </template>
      </AppTable>
    </AppPanel>

    <AppPanel title="关于工具" dense>
      <p class="tools__note">
        工具任务与转换任务分开排队，共用同一 CPU 信号量。去水印只做尽力而为，
        原文件始终保留，输出为新文件；执行前需确认对文档拥有处理权限。
      </p>
    </AppPanel>
  </AppPage>
</template>

<style scoped>
.tools__search {
  max-width: 240px;
  min-width: 180px;
}

.tools__loading {
  padding: var(--at-space-4) 0;
}

.tools__note {
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
  line-height: var(--at-line-normal);
}

.tools__task-name {
  font-weight: 600;
}

.tools__task-files {
  display: inline-block;
  max-width: 220px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  vertical-align: middle;
}

.tools__actions {
  display: flex;
  gap: var(--at-space-1);
  justify-content: flex-end;
}
</style>
