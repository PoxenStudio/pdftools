<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import FileSummary from '@/components/business/FileSummary.vue'
import ToolPicker from '@/components/business/ToolPicker.vue'
import ConvertOptionsForm from '@/components/business/ConvertOptionsForm.vue'
import ToolOptionsForm from '@/components/business/ToolOptionsForm.vue'
import { TOOL_CATALOG, findTool, type ToolDefinition } from '@/components/business/toolCatalog'
import { errorMessage } from '@/api/client'
import { createJob } from '@/api/jobs'
import { analyzeWatermark, createToolTask, listTools } from '@/api/tools'
import type { Job, ToolSpec, ToolTask, UploadSession } from '@/api/types'
import { useConvertForm } from '@/composables/useConvertForm'
import { formatDateTime } from '@/composables/useFormat'
import { engineIssue } from '@/composables/useEngine'
import { useSystemStore } from '@/stores/system'
import { useToastStore } from '@/stores/toast'

const props = withDefaults(
  defineProps<{
    session: UploadSession
    submitting?: boolean
    initialTool?: string
  }>(),
  {
    submitting: false,
    initialTool: 'convert-epub',
  },
)

const emit = defineEmits<{
  submitted: [job: Job]
  'submitted-tool': [task: ToolTask]
}>()

const system = useSystemStore()
const toast = useToastStore()

const selectedFile = ref(0)
const selectedTool = ref<string | null>(props.initialTool)
const form = useConvertForm(() => system.capabilities, () => system.settings)
const submittingLocal = ref(false)
const submitError = ref<string | null>(null)

const toolSpecs = ref<ToolSpec[]>([])
const toolsLoading = ref(false)
const toolsError = ref<string | null>(null)
const toolOptions = ref<Record<string, unknown>>({})

const tool = computed(() => findTool(selectedTool.value))
const currentSpec = computed(
  () => toolSpecs.value.find((spec) => spec.id === selectedTool.value) ?? null,
)
const currentFile = computed(() => props.session.files[selectedFile.value] ?? null)
const busy = computed(() => submittingLocal.value || props.submitting)

const issue = computed(() => {
  if (!currentFile.value) {
    return '上传会话中没有文件'
  }
  if (!tool.value) {
    return ''
  }
  if (tool.value.id === 'convert-epub') {
    return currentFile.value.encrypted
      ? '该文件已加密，暂不支持转换'
      : engineIssue(
          form.value.options.engine,
          system.capabilities,
          form.value.options.allow_remote,
        )
  }
  const spec = currentSpec.value
  if (!spec) {
    return toolsLoading.value ? '' : '工具参数尚未加载'
  }
  if (spec.input.kind === 'image') {
    return '图片转 PDF 需要通过 API 或 CLI 直接上传图片'
  }
  if (spec.id === 'merge' && props.session.files.length < 2) {
    return '合并至少需要 2 个文件，请重新上传'
  }
  if (currentFile.value.encrypted && spec.id !== 'decrypt') {
    return '该文件已加密，请先使用解密工具处理'
  }
  if (spec.id === 'decrypt' && !String(toolOptions.value.password ?? '').trim()) {
    return '请输入 PDF 打开密码'
  }
  if (spec.id === 'watermark-remove' && toolOptions.value.confirm_authorized !== true) {
    return '请先勾选“确认有权处理该文档”'
  }
  return ''
})

const canSubmit = computed(
  () =>
    tool.value?.available === true &&
    !issue.value &&
    !busy.value &&
    (tool.value.id === 'convert-epub' || Boolean(currentSpec.value)),
)

onMounted(() => {
  if (!system.capabilities || !system.settings) {
    void system.load()
  }
  void loadTools()
})

async function loadTools(): Promise<void> {
  if (toolSpecs.value.length) {
    applyInitialTool()
    return
  }
  toolsLoading.value = true
  toolsError.value = null
  try {
    const data = await listTools()
    toolSpecs.value = data.items
    applyInitialTool()
  } catch (error) {
    toolsError.value = errorMessage(error)
  } finally {
    toolsLoading.value = false
  }
}

function applyInitialTool(): void {
  const requested = props.initialTool
  if (requested && requested !== 'convert-epub' && toolSpecs.value.some((spec) => spec.id === requested)) {
    initOptions(toolSpecs.value.find((spec) => spec.id === requested) ?? null)
  } else if (selectedTool.value && selectedTool.value !== 'convert-epub') {
    initOptions(currentSpec.value)
  }
}

function initOptions(spec: ToolSpec | null): void {
  if (!spec) {
    toolOptions.value = {}
    return
  }
  const next: Record<string, unknown> = {}
  for (const field of spec.fields) {
    if (field.type === 'string[]' || field.type === 'rect[]') {
      next[field.name] = field.default ?? []
    } else if (field.type === 'bool') {
      next[field.name] = field.default ?? false
    } else if (field.default !== undefined) {
      next[field.name] = field.default
    } else if (field.type === 'int' || field.type === 'float') {
      next[field.name] = field.min ?? 0
    } else {
      next[field.name] = ''
    }
  }
  toolOptions.value = next
}

function onToolSelect(selected: ToolDefinition): void {
  selectedTool.value = selected.id
  if (selected.id === 'convert-epub') {
    return
  }
  if (!selected.available) {
    toast.show(`${selected.name}将在 ${selected.reason ?? '后续版本'} 提供`, 'info')
    return
  }
  const spec = toolSpecs.value.find((item) => item.id === selected.id) ?? null
  if (!spec) {
    toast.show(`${selected.name}参数尚未加载，请稍后再试`, 'info')
    return
  }
  initOptions(spec)
}

async function submit(): Promise<void> {
  if (!canSubmit.value || !currentFile.value || !tool.value) {
    return
  }
  submittingLocal.value = true
  submitError.value = null
  try {
    if (tool.value.id === 'convert-epub') {
      const job = await createJob({
        upload_id: props.session.id,
        file_index: selectedFile.value,
        options: form.value.options,
        metadata: form.value.metadata,
      })
      toast.success('转换任务已创建')
      emit('submitted', job)
      return
    }
    const task = await createToolTask(tool.value.id, {
      upload_id: props.session.id,
      file_index: selectedFile.value,
      options: cleanOptions(),
    })
    toast.success(`${tool.value.name}任务已创建`)
    emit('submitted-tool', task)
  } catch (error) {
    submitError.value = errorMessage(error)
    toast.error(submitError.value)
  } finally {
    submittingLocal.value = false
  }
}

async function analyze(): Promise<void> {
  if (busy.value || !currentSpec.value) {
    return
  }
  submittingLocal.value = true
  submitError.value = null
  try {
    const task = await analyzeWatermark({
      upload_id: props.session.id,
      file_index: selectedFile.value,
      options: { pages: String(toolOptions.value.pages ?? 'all') },
    })
    toast.success('水印分析任务已创建')
    emit('submitted-tool', task)
  } catch (error) {
    submitError.value = errorMessage(error)
    toast.error(submitError.value)
  } finally {
    submittingLocal.value = false
  }
}

function cleanOptions(): Record<string, unknown> {
  const next: Record<string, unknown> = {}
  for (const field of currentSpec.value?.fields ?? []) {
    if (field.type === 'file') {
      continue
    }
    next[field.name] = toolOptions.value[field.name]
  }
  return next
}
</script>

<template>
  <div class="workspace-console">
    <aside class="workspace-console__aside">
      <AppPanel title="文件" dense>
        <FileSummary
          :files="session.files"
          :selected-index="selectedFile"
          :selectable="session.files.length > 1"
          @select="selectedFile = $event"
        />
        <p class="workspace-console__expiry">
          上传会话保留至 {{ formatDateTime(session.expires_at) }}
        </p>
      </AppPanel>
      <slot name="aside" />
    </aside>

    <div class="workspace-console__main at-stack">
      <div class="workspace-console__intro">
        <h2 class="workspace-console__question">这份文档，你想怎么用？</h2>
        <p class="workspace-console__desc">
          先选工具，再调整参数。只有开始执行时才会消费上传会话。
        </p>
      </div>

      <AppPanel title="选择工具" subtitle="转 EPUB 固定第一项，其余工具按分组排列">
        <ToolPicker
          :model-value="selectedTool"
          :tools="TOOL_CATALOG"
          @update:model-value="selectedTool = $event"
          @select="onToolSelect"
        />
      </AppPanel>

      <AppPanel v-if="tool && !tool.available" :title="tool.name">
        <AppEmptyState
          icon="mdi-timer-sand"
          :title="`${tool.name}暂未在此入口开放`"
          description="可以改用 API 或 CLI 处理这类文件。"
        />
      </AppPanel>

      <template v-else-if="tool">
        <AppPanel v-if="tool.id === 'convert-epub'" title="转换参数" subtitle="默认参数适合大多数扫描件">
          <ConvertOptionsForm
            v-model="form"
            :capabilities="system.capabilities"
            :disabled="busy"
          />
        </AppPanel>

        <AppPanel v-else title="工具参数" subtitle="参数由服务端返回的 schema 生成">
          <div v-if="toolsLoading" class="workspace-console__loading" aria-live="polite">
            <v-progress-linear indeterminate color="primary" />
          </div>
          <p v-else-if="toolsError" class="workspace-console__error">{{ toolsError }}</p>
          <ToolOptionsForm
            v-else-if="currentSpec"
            :tool="currentSpec"
            v-model="toolOptions"
            :disabled="busy"
          />
          <AppEmptyState
            v-else
            icon="mdi-tools"
            title="参数尚未加载"
            description="请稍后再试，或刷新页面。"
          />
        </AppPanel>

        <AppPanel v-if="submitError" title="提交失败">
          <p class="workspace-console__error">{{ submitError }}</p>
        </AppPanel>

        <div class="workspace-console__submit">
          <p v-if="issue" class="workspace-console__issue">{{ issue }}</p>
          <v-btn
            v-if="tool.id === 'watermark-remove'"
            variant="outlined"
            color="primary"
            rounded="lg"
            :disabled="busy || !currentSpec"
            @click="analyze"
          >
            先分析水印
          </v-btn>
          <v-btn
            color="primary"
            size="large"
            rounded="lg"
            :loading="busy"
            :disabled="!canSubmit"
            @click="submit"
          >
            {{ tool.id === 'convert-epub' ? '开始转换' : `开始${tool.name}` }}
          </v-btn>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.workspace-console {
  display: grid;
  grid-template-columns: 280px minmax(0, 1fr);
  gap: var(--at-space-4);
  align-items: start;
}

.workspace-console__aside {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-4);
  position: sticky;
  top: var(--at-space-4);
}

.workspace-console__expiry {
  padding: var(--at-space-2) var(--at-space-4) var(--at-space-3);
  font-size: var(--at-font-xs);
  color: var(--at-text-tertiary);
}

.workspace-console__main {
  min-width: 0;
}

.workspace-console__intro {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-1);
}

.workspace-console__question {
  font-size: 22px;
  font-weight: 600;
}

.workspace-console__desc {
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
}

.workspace-console__loading {
  padding: var(--at-space-3) 0;
}

.workspace-console__error {
  font-size: var(--at-font-md);
  color: var(--at-color-danger);
  overflow-wrap: anywhere;
}

.workspace-console__submit {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: var(--at-space-4);
  flex-wrap: wrap;
}

.workspace-console__issue {
  font-size: var(--at-font-md);
  color: var(--at-color-warning);
}

@media (max-width: 959px) {
  .workspace-console {
    grid-template-columns: minmax(0, 1fr);
  }

  .workspace-console__aside {
    position: static;
  }
}
</style>
