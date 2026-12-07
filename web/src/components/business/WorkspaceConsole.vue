<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import FileSummary from '@/components/business/FileSummary.vue'
import ToolPicker from '@/components/business/ToolPicker.vue'
import ConvertOptionsForm from '@/components/business/ConvertOptionsForm.vue'
import { TOOL_CATALOG, findTool, type ToolDefinition } from '@/components/business/toolCatalog'
import { errorMessage } from '@/api/client'
import { createJob } from '@/api/jobs'
import type { Job, UploadSession } from '@/api/types'
import { useConvertForm } from '@/composables/useConvertForm'
import { formatDateTime } from '@/composables/useFormat'
import { engineIssue } from '@/composables/useEngine'
import { useSystemStore } from '@/stores/system'
import { useToastStore } from '@/stores/toast'

const props = withDefaults(
  defineProps<{
    session: UploadSession
    submitting?: boolean
  }>(),
  {
    submitting: false,
  },
)

const emit = defineEmits<{ submitted: [job: Job] }>()

const system = useSystemStore()
const toast = useToastStore()

const selectedFile = ref(0)
const selectedTool = ref<string | null>('convert-epub')
const form = useConvertForm(() => system.capabilities, () => system.settings)
const submittingLocal = ref(false)
const submitError = ref<string | null>(null)

const tool = computed(() => findTool(selectedTool.value))
const currentFile = computed(() => props.session.files[selectedFile.value] ?? null)
const issue = computed(() => {
  if (!currentFile.value) {
    return '上传会话中没有文件'
  }
  if (currentFile.value.encrypted) {
    return '该文件已加密，暂不支持转换'
  }
  return engineIssue(
    form.value.options.engine,
    system.capabilities,
    form.value.options.allow_remote,
  )
})
const canSubmit = computed(
  () =>
    tool.value?.available === true &&
    !issue.value &&
    !submittingLocal.value &&
    !props.submitting,
)
const busy = computed(() => submittingLocal.value || props.submitting)

onMounted(() => {
  if (!system.capabilities || !system.settings) {
    void system.load()
  }
})

function onToolSelect(selected: ToolDefinition): void {
  if (!selected.available) {
    selectedTool.value = selected.id
    toast.show(`${selected.name}将在 ${selected.reason ?? '后续版本'} 提供`, 'info')
  }
}

async function submit(): Promise<void> {
  if (!canSubmit.value || !currentFile.value) {
    return
  }
  submittingLocal.value = true
  submitError.value = null
  try {
    const job = await createJob({
      upload_id: props.session.id,
      file_index: selectedFile.value,
      options: form.value.options,
      metadata: form.value.metadata,
    })
    toast.success('转换任务已创建')
    emit('submitted', job)
  } catch (error) {
    submitError.value = errorMessage(error)
    toast.error(submitError.value)
  } finally {
    submittingLocal.value = false
  }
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
          先选工具，再调整参数。只有点击开始转换时才会消费上传会话。
        </p>
      </div>

      <AppPanel title="选择工具" subtitle="转换固定第一项，其余工具按分组排列">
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
          :title="`${tool.name}将在${tool.reason ?? '后续版本'}提供`"
          description="当前版本只提供转 EPUB。工具上线后可在同一入口继续使用已上传文件。"
        />
      </AppPanel>

      <template v-else-if="tool">
        <AppPanel title="转换参数" subtitle="默认参数适合大多数扫描件">
          <ConvertOptionsForm
            v-model="form"
            :capabilities="system.capabilities"
            :disabled="busy"
          />
        </AppPanel>

        <AppPanel v-if="submitError" title="提交失败">
          <p class="workspace-console__error">{{ submitError }}</p>
        </AppPanel>

        <div class="workspace-console__submit">
          <p v-if="issue" class="workspace-console__issue">{{ issue }}</p>
          <v-btn
            color="primary"
            size="large"
            rounded="lg"
            :loading="busy"
            :disabled="!canSubmit"
            @click="submit"
          >
            开始转换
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
