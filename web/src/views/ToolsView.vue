<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppEmptyState from '@/components/base/AppEmptyState.vue'
import AppPage from '@/components/base/AppPage.vue'
import AppPanel from '@/components/base/AppPanel.vue'
import ToolPicker from '@/components/business/ToolPicker.vue'
import {
  findTool,
  TOOL_CATALOG,
  type ToolDefinition,
} from '@/components/business/toolCatalog'
import { useToastStore } from '@/stores/toast'

const route = useRoute()
const router = useRouter()
const toast = useToastStore()

const search = ref('')
const selected = ref<string | null>('convert-epub')

const filtered = computed(() => {
  const keyword = search.value.trim().toLowerCase()
  if (!keyword) {
    return TOOL_CATALOG
  }
  return TOOL_CATALOG.filter(
    (tool) =>
      tool.name.toLowerCase().includes(keyword) ||
      tool.description.toLowerCase().includes(keyword),
  )
})

const availableCount = computed(() => TOOL_CATALOG.filter((tool) => tool.available).length)

onMounted(() => {
  const requested = typeof route.query.tool === 'string' ? route.query.tool : ''
  if (!requested) {
    return
  }
  const tool = findTool(requested)
  if (!tool) {
    return
  }
  selected.value = tool.id
  if (tool.id === 'convert-epub') {
    void router.push('/jobs/new')
    return
  }
  toast.show(`${tool.name}将在 ${tool.reason ?? '后续版本'} 提供`, 'info')
})

function onSelect(tool: ToolDefinition): void {
  selected.value = tool.id
  if (tool.id === 'convert-epub') {
    void router.push('/jobs/new')
    return
  }
  toast.show(`${tool.name}将在 ${tool.reason ?? '后续版本'} 提供`, 'info')
}
</script>

<template>
  <AppPage
    title="PDF 工具"
    description="转换与整理入口。当前版本只开放转 EPUB，其余工具将在后续版本提供。"
  >
    <template #actions>
      <v-btn color="primary" rounded="lg" prepend-icon="mdi-plus" to="/jobs/new">
        新建转换
      </v-btn>
    </template>

    <AppPanel
      title="工具目录"
      :subtitle="`共 ${TOOL_CATALOG.length} 个工具，${availableCount} 个可用`"
    >
      <template #actions>
        <v-text-field
          v-model="search"
          class="tools__search"
          density="compact"
          variant="outlined"
          placeholder="搜索工具"
          prepend-inner-icon="mdi-magnify"
          hide-details
          clearable
        />
      </template>

      <ToolPicker
        v-if="filtered.length"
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

    <AppPanel title="关于工具目录" dense>
      <p class="tools__note">
        M5 会补齐合并、拆分、压缩、加密、水印与提取等 PDF 工具，并复用同一上传会话。
        当前仅转 EPUB 可用，选择其他工具会提示上线时间，不会中断正在编辑的文件。
      </p>
    </AppPanel>
  </AppPage>
</template>

<style scoped>
.tools__search {
  max-width: 240px;
  min-width: 180px;
}

.tools__note {
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
  line-height: var(--at-line-normal);
}
</style>
