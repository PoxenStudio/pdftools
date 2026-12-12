<script setup lang="ts">
import { computed, ref } from 'vue'

import AppPanel from '@/components/base/AppPanel.vue'
import type {
  Capabilities,
  ChapterSplit,
  EngineName,
  HeaderFooterMode,
  JobMetadata,
  JobOptionsInput,
  LangName,
} from '@/api/types'
import { engineIssue, engineOptions } from '@/composables/useEngine'

import type { ConvertFormValue } from './types'

const props = withDefaults(
  defineProps<{
    modelValue: ConvertFormValue
    capabilities: Capabilities | null
    disabled?: boolean
  }>(),
  {
    disabled: false,
  },
)

const emit = defineEmits<{ 'update:modelValue': [value: ConvertFormValue] }>()

const showAdvanced = ref(false)
const options = computed(() => props.modelValue.options)
const metadata = computed(() => props.modelValue.metadata)
const engineList = computed(() => engineOptions(props.capabilities))
const engineItems = computed(() =>
  engineList.value.map((item) => ({
    title: item.title,
    value: item.value,
    props: { disabled: item.disabled },
  })),
)
const engineHint = computed(
  () => engineList.value.find((item) => item.value === options.value.engine)?.hint ?? '',
)
const issue = computed(() =>
  engineIssue(options.value.engine, props.capabilities, options.value.allow_remote),
)

const dpiItems = [150, 200, 250, 300]
const langItems = [
  { title: '中文', value: 'zh' },
  { title: '英文', value: 'en' },
]
const tocItems = [1, 2, 3]
const splitItems = [
  { title: '自动', value: 'auto' },
  { title: '按标题', value: 'heading' },
  { title: '按正则', value: 'regex' },
  { title: '固定页数', value: 'fixed' },
]
const headerFooterItems = [
  { title: '自动识别并删除', value: 'auto' },
  { title: '强制删除', value: 'strip' },
  { title: '保留', value: 'keep' },
]

type OptionValue = JobOptionsInput[keyof JobOptionsInput]

function setOption(key: keyof JobOptionsInput, value: OptionValue): void {
  const nextOptions = { ...props.modelValue.options, [key]: value } as JobOptionsInput
  emit('update:modelValue', {
    options: nextOptions,
    metadata: { ...props.modelValue.metadata },
  })
}

function setMetadata(key: keyof JobMetadata, value: string): void {
  emit('update:modelValue', {
    options: { ...props.modelValue.options },
    metadata: { ...props.modelValue.metadata, [key]: value },
  })
}

function toInteger(value: unknown, fallback: number): number {
  const parsed = Number(value)
  return Number.isFinite(parsed) ? Math.max(0, Math.trunc(parsed)) : fallback
}

function onEngine(value: EngineName): void {
  setOption('engine', value)
}

function onDpi(value: number): void {
  setOption('dpi', value)
}

function onLang(value: LangName): void {
  setOption('lang', value)
}

function onTocDepth(value: number): void {
  setOption('toc_depth', value)
}

function onChapterSplit(value: ChapterSplit): void {
  setOption('chapter_split', value)
}

function onHeaderFooter(value: HeaderFooterMode): void {
  setOption('page_header_footer', value)
}

function onFixedPages(value: unknown): void {
  setOption('fixed_chapter_pages', Math.min(100, Math.max(1, toInteger(value, 20))))
}

function onTestMode(value: unknown): void {
  setOption('max_pages', Boolean(value) ? 10 : 0)
}

function onTestPages(value: unknown): void {
  setOption('max_pages', Math.max(1, toInteger(value, 10)))
}

function onSkipPages(value: string): void {
  setOption('skip_pages', value)
}

function onDropPages(value: string): void {
  setOption('drop_pages', value)
}

function onAllowRemote(value: unknown): void {
  setOption('allow_remote', Boolean(value))
}

function onNoImages(value: unknown): void {
  setOption('no_images', Boolean(value))
}

function onNoTables(value: unknown): void {
  setOption('no_tables', Boolean(value))
}

function onFormula(value: unknown): void {
  setOption('formula', Boolean(value))
}
</script>

<template>
  <div class="convert-form">
    <div class="convert-form__grid">
      <div class="convert-form__full">
        <v-select
          :model-value="options.engine"
          :items="engineItems"
          item-title="title"
          item-value="value"
          label="引擎"
          :disabled="disabled"
          @update:model-value="onEngine"
        />
        <p v-if="engineHint" class="convert-form__hint">{{ engineHint }}</p>
      </div>
      <v-select
        :model-value="options.dpi"
        :items="dpiItems"
        label="渲染 DPI"
        :disabled="disabled"
        @update:model-value="onDpi"
      />
      <v-select
        :model-value="options.lang"
        :items="langItems"
        item-title="title"
        item-value="value"
        label="语言"
        :disabled="disabled"
        @update:model-value="onLang"
      />
      <v-select
        :model-value="options.toc_depth"
        :items="tocItems"
        label="目录层级"
        :disabled="disabled"
        @update:model-value="onTocDepth"
      />
      <v-text-field
        :model-value="options.skip_pages"
        label="跳过识别的页"
        placeholder="如 1,2,15"
        :disabled="disabled"
        @update:model-value="onSkipPages"
      />
      <v-text-field
        :model-value="options.drop_pages"
        label="删除的页"
        placeholder="如 3,4"
        hint="不会出现在 EPUB 中"
        persistent-hint
        :disabled="disabled"
        @update:model-value="onDropPages"
      />
      <div class="convert-form__switch">
        <v-switch
          :model-value="options.allow_remote"
          color="primary"
          label="允许把页面图发送到远程接口"
          hide-details="auto"
          :disabled="disabled"
          @update:model-value="onAllowRemote"
        />
        <p class="convert-form__hint">默认关闭；开启后仅任务级设置仍生效。</p>
      </div>
    </div>

    <p v-if="issue" class="convert-form__issue">{{ issue }}</p>

    <div class="convert-form__advanced">
      <button
        type="button"
        class="convert-form__toggle"
        :aria-expanded="showAdvanced"
        aria-controls="convert-advanced-options"
        @click="showAdvanced = !showAdvanced"
      >
        <v-icon :icon="showAdvanced ? 'mdi-chevron-down' : 'mdi-chevron-right'" size="18" />
        <span>高级参数</span>
      </button>
      <div
        v-if="showAdvanced"
        id="convert-advanced-options"
        class="convert-form__grid convert-form__advanced-body"
      >
        <v-select
          :model-value="options.chapter_split"
          :items="splitItems"
          item-title="title"
          item-value="value"
          label="章节切分"
          :disabled="disabled"
          @update:model-value="onChapterSplit"
        />
        <v-text-field
          v-if="options.chapter_split === 'fixed'"
          :model-value="options.fixed_chapter_pages"
          type="number"
          min="1"
          max="100"
          label="每章页数"
          :disabled="disabled"
          @update:model-value="onFixedPages"
        />
        <v-select
          :model-value="options.page_header_footer"
          :items="headerFooterItems"
          item-title="title"
          item-value="value"
          label="页眉页脚"
          :disabled="disabled"
          @update:model-value="onHeaderFooter"
        />
        <div class="convert-form__full convert-form__test">
          <v-checkbox
            :model-value="options.max_pages > 0"
            label="先指定页数进行测试"
            hide-details
            density="compact"
            :disabled="disabled"
            @update:model-value="onTestMode"
          />
          <v-text-field
            v-if="options.max_pages > 0"
            :model-value="options.max_pages"
            type="number"
            min="1"
            label="测试页数"
            :disabled="disabled"
            @update:model-value="onTestPages"
          />
        </div>
        <div class="convert-form__full convert-form__checks">
          <v-checkbox
            :model-value="options.no_images"
            label="关闭插图提取（排障用）"
            hide-details
            density="compact"
            :disabled="disabled"
            @update:model-value="onNoImages"
          />
          <v-checkbox
            :model-value="options.no_tables"
            label="关闭表格转换（排障用）"
            hide-details
            density="compact"
            :disabled="disabled"
            @update:model-value="onNoTables"
          />
          <v-checkbox
            :model-value="options.formula"
            label="开启公式识别"
            hide-details
            density="compact"
            :disabled="disabled"
            @update:model-value="onFormula"
          />
        </div>
        <p class="convert-form__hint convert-form__full">
          公式识别默认关闭，Docling 与 PaddleOCR 结构解析可开启，需先下载对应公式模型；关闭时公式区域输出占位符。
        </p>
      </div>
    </div>

    <AppPanel title="元数据（可选）" dense collapsible default-collapsed>
      <div class="convert-form__grid">
        <v-text-field
          :model-value="metadata.title"
          label="书名"
          :disabled="disabled"
          @update:model-value="setMetadata('title', $event)"
        />
        <v-text-field
          :model-value="metadata.author"
          label="作者"
          :disabled="disabled"
          @update:model-value="setMetadata('author', $event)"
        />
        <v-text-field
          :model-value="metadata.publisher"
          label="出版社"
          :disabled="disabled"
          @update:model-value="setMetadata('publisher', $event)"
        />
        <v-text-field
          :model-value="metadata.date"
          label="出版时间"
          placeholder="如 2024-01-01"
          :disabled="disabled"
          @update:model-value="setMetadata('date', $event)"
        />
        <v-textarea
          :model-value="metadata.description"
          label="简介"
          rows="3"
          auto-grow
          class="convert-form__full"
          :disabled="disabled"
          @update:model-value="setMetadata('description', $event)"
        />
      </div>
      <p class="convert-form__hint">留空时从 PDF 的 Info 与 XMP 读取，读不到保持为空。</p>
    </AppPanel>
  </div>
</template>

<style scoped>
.convert-form {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-4);
}

.convert-form__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--at-space-3) var(--at-space-4);
}

.convert-form__full {
  grid-column: 1 / -1;
}

.convert-form__hint {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.convert-form__issue {
  padding: var(--at-space-2) var(--at-space-3);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-tint-peach);
  color: var(--at-text-warning);
  font-size: var(--at-font-md);
}

.convert-form__switch {
  display: flex;
  flex-direction: column;
  justify-content: center;
}

.convert-form__advanced {
  border-top: 1px solid var(--at-border-soft);
  padding-top: var(--at-space-3);
}

.convert-form__toggle {
  display: flex;
  align-items: center;
  gap: var(--at-space-1);
  min-height: 24px;
  padding: 2px 0;
  border: 0;
  background: transparent;
  color: var(--at-text-secondary);
  font-size: var(--at-font-md);
  font-weight: 600;
  cursor: pointer;
}

.convert-form__advanced-body {
  margin-top: var(--at-space-3);
}

.convert-form__checks {
  display: flex;
  flex-wrap: wrap;
  gap: var(--at-space-4);
}

.convert-form__test {
  display: flex;
  align-items: center;
  gap: var(--at-space-4);
}

.convert-form__test :deep(.v-input) {
  max-width: 200px;
}

@media (max-width: 719px) {
  .convert-form__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
