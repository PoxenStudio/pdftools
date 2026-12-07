<script setup lang="ts">
import { computed, reactive } from 'vue'

import type { ToolField, ToolSpec } from '@/api/types'

const props = withDefaults(
  defineProps<{
    tool: ToolSpec
    modelValue: Record<string, unknown>
    disabled?: boolean
  }>(),
  { disabled: false },
)

const emit = defineEmits<{ 'update:modelValue': [value: Record<string, unknown>] }>()

const ENUM_LABELS: Record<string, string> = {
  auto: '自动',
  layer: '图层/注记',
  keyword: '关键词',
  region: '区域',
  default: '默认',
  image: '图片优化',
  pdf: '结构优化',
  read: '读取',
  update: '修改',
  png: 'PNG',
  jpeg: 'JPEG',
  center: '居中',
  'top-left': '左上',
  'top-center': '顶部居中',
  'top-right': '右上',
  'bottom-left': '左下',
  'bottom-center': '底部居中',
  'bottom-right': '右下',
  '90': '顺时针 90°',
  '180': '180°',
  '270': '顺时针 270°',
}

const rawText = reactive<Record<string, string>>({})

for (const field of props.tool.fields) {
  if (field.type === 'string[]') {
    rawText[field.name] = ((props.modelValue[field.name] as string[] | undefined) ?? []).join('\n')
  }
  if (field.type === 'rect[]') {
    const rects = (props.modelValue[field.name] as number[][] | undefined) ?? []
    rawText[field.name] = rects.map((rect) => rect.join(',')).join('\n')
  }
}

const previewOptions = computed(() => props.modelValue)

const previewPageStyle = computed(() => {
  const position = String(previewOptions.value.position ?? 'center')
  return {
    justifyContent:
      position.endsWith('left') ? 'flex-start' : position.endsWith('right') ? 'flex-end' : 'center',
    alignItems: position.startsWith('top')
      ? 'flex-start'
      : position.startsWith('bottom')
        ? 'flex-end'
        : 'center',
  }
})

const previewTextStyle = computed(() => {
  const rotation = Number(previewOptions.value.rotation ?? 45)
  const opacity = Number(previewOptions.value.opacity ?? 0.5)
  return {
    opacity: String(Math.min(1, Math.max(0.05, opacity))),
    transform: `rotate(${rotation}deg)`,
  }
})

function update(name: string, value: unknown): void {
  emit('update:modelValue', { ...props.modelValue, [name]: value })
}

function valueOf(field: ToolField): unknown {
  return props.modelValue[field.name] ?? field.default ?? ''
}

function enumItems(field: ToolField): Array<{ title: string; value: string }> {
  return (field.values ?? []).map((value) => ({ title: ENUM_LABELS[value] ?? value, value }))
}

function textValue(field: ToolField): string {
  return String(valueOf(field) ?? '')
}

function numberValue(field: ToolField): number | string {
  const value = valueOf(field)
  return typeof value === 'number' ? value : Number(value) || (field.min ?? 0)
}

function onText(field: ToolField, value: string): void {
  if (field.type === 'string[]') {
    rawText[field.name] = value
    update(
      field.name,
      value
        .split('\n')
        .map((item) => item.trim())
        .filter(Boolean),
    )
    return
  }
  if (field.type === 'rect[]') {
    rawText[field.name] = value
    const rects = value
      .split('\n')
      .map((line) => line.split(',').map((part) => Number(part.trim())))
      .filter((rect) => rect.length === 4 && rect.every((number) => Number.isFinite(number)))
    update(field.name, rects)
    return
  }
  update(field.name, value)
}

function onNumber(field: ToolField, value: string): void {
  const parsed = Number(value)
  if (!Number.isFinite(parsed)) {
    return
  }
  update(field.name, field.type === 'int' ? Math.trunc(parsed) : parsed)
}

function onBool(field: ToolField, value: boolean | null): void {
  update(field.name, Boolean(value))
}
</script>

<template>
  <div class="tool-form">
    <div class="tool-form__grid">
      <template v-for="field in tool.fields" :key="field.name">
        <v-select
          v-if="field.type === 'enum'"
          :model-value="String(valueOf(field))"
          :items="enumItems(field)"
          :label="field.label"
          :disabled="disabled"
          variant="outlined"
          density="compact"
          hide-details="auto"
          @update:model-value="update(field.name, $event)"
        />
        <v-text-field
          v-else-if="field.type === 'int' || field.type === 'float'"
          :model-value="numberValue(field)"
          type="number"
          :label="field.label"
          :min="field.min"
          :max="field.max"
          :step="field.type === 'float' ? 0.1 : 1"
          :disabled="disabled"
          variant="outlined"
          density="compact"
          hide-details="auto"
          @update:model-value="onNumber(field, String($event))"
        />
        <v-switch
          v-else-if="field.type === 'bool'"
          :model-value="Boolean(valueOf(field))"
          :label="field.label"
          :disabled="disabled"
          color="primary"
          density="compact"
          hide-details
          @update:model-value="onBool(field, $event)"
        />
        <v-textarea
          v-else-if="field.type === 'string[]' || field.type === 'rect[]'"
          :model-value="rawText[field.name]"
          :label="field.label"
          :hint="field.hint || (field.type === 'rect[]' ? '每行一个区域：x0,y0,x1,y1' : '每行一个值')"
          :disabled="disabled"
          variant="outlined"
          density="compact"
          rows="3"
          auto-grow
          persistent-hint
          @update:model-value="onText(field, String($event))"
        />
        <v-file-input
          v-else-if="field.type === 'file'"
          :label="field.label"
          :hint="field.hint || '图片水印请通过 CLI 或直接上传接口处理'"
          :disabled="true"
          variant="outlined"
          density="compact"
          prepend-icon=""
          prepend-inner-icon="mdi-image-outline"
          persistent-hint
        />
        <v-text-field
          v-else
          :model-value="textValue(field)"
          :label="field.label"
          :hint="field.hint"
          :type="field.name.toLowerCase().includes('password') ? 'password' : 'text'"
          :disabled="disabled"
          variant="outlined"
          density="compact"
          hide-details="auto"
          @update:model-value="onText(field, String($event))"
        />
      </template>
    </div>

    <div v-if="tool.id === 'watermark-add'" class="tool-form__preview">
      <p class="tool-form__preview-label">位置预览</p>
      <div class="tool-form__page" :style="previewPageStyle">
        <span class="tool-form__watermark" :style="previewTextStyle">
          {{ String(previewOptions.text || 'DRAFT') }}
        </span>
      </div>
    </div>

    <p v-if="tool.note" class="tool-form__note">{{ tool.note }}</p>
  </div>
</template>

<style scoped>
.tool-form {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-3);
}

.tool-form__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: var(--at-space-3);
}

.tool-form__preview {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-1);
}

.tool-form__preview-label {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.tool-form__page {
  position: relative;
  display: flex;
  width: 180px;
  height: 240px;
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-bg-surface);
  padding: var(--at-space-3);
  overflow: hidden;
}

.tool-form__watermark {
  font-size: 18px;
  font-weight: 600;
  color: var(--at-color-primary);
  white-space: nowrap;
}

.tool-form__note {
  font-size: var(--at-font-sm);
  color: var(--at-text-tertiary);
  line-height: var(--at-line-normal);
}

@media (max-width: 959px) {
  .tool-form__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
