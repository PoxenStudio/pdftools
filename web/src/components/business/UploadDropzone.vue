<script setup lang="ts">
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{
    multiple?: boolean
    disabled?: boolean
    hint?: string
  }>(),
  {
    multiple: true,
    disabled: false,
    hint: '支持 PDF，最多 10 个文件，单文件与单次合计不超过 500MB',
  },
)

const emit = defineEmits<{
  files: [files: File[]]
  error: [message: string]
}>()

const input = ref<HTMLInputElement | null>(null)
const dragging = ref(false)

function openPicker(): void {
  if (props.disabled) {
    return
  }
  input.value?.click()
}

function acceptFiles(list: FileList | null): void {
  if (!list || !list.length) {
    return
  }
  const files = Array.from(list)
  const valid = files.filter((file) => file.name.toLowerCase().endsWith('.pdf'))
  if (valid.length !== files.length) {
    emit('error', '只接受 .pdf 文件，其他文件已忽略')
  }
  if (!valid.length) {
    return
  }
  emit('files', props.multiple ? valid.slice(0, 10) : valid.slice(0, 1))
}

function onChange(event: Event): void {
  const target = event.target as HTMLInputElement
  acceptFiles(target.files)
  target.value = ''
}

function onDrop(event: DragEvent): void {
  dragging.value = false
  if (props.disabled) {
    return
  }
  acceptFiles(event.dataTransfer?.files ?? null)
}

function onDragOver(): void {
  if (!props.disabled) {
    dragging.value = true
  }
}

function onDragLeave(): void {
  dragging.value = false
}
</script>

<template>
  <div
    class="upload-dropzone"
    :class="{ 'upload-dropzone--dragging': dragging, 'upload-dropzone--disabled': disabled }"
    role="button"
    tabindex="0"
    :aria-disabled="disabled"
    aria-label="上传 PDF 文件"
    @click="openPicker"
    @keydown.enter.prevent="openPicker"
    @keydown.space.prevent="openPicker"
    @dragover.prevent="onDragOver"
    @dragleave="onDragLeave"
    @drop.prevent="onDrop"
  >
    <input
      ref="input"
      class="upload-dropzone__input"
      type="file"
      aria-label="选择 PDF 文件"
      accept="application/pdf,.pdf"
      :multiple="multiple"
      :disabled="disabled"
      @change="onChange"
    />
    <v-icon icon="mdi-file-pdf-box" size="44" class="upload-dropzone__icon" />
    <p class="upload-dropzone__title">拖拽 PDF 到这里，或点击选择文件</p>
    <p class="upload-dropzone__hint">{{ hint }}</p>
  </div>
</template>

<style scoped>
.upload-dropzone {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: var(--at-space-2);
  padding: var(--at-space-8) var(--at-space-4);
  border: 1px dashed var(--at-border-strong);
  border-radius: var(--at-radius-lg);
  background: var(--at-bg-soft);
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.upload-dropzone:hover,
.upload-dropzone--dragging {
  border-color: var(--at-color-primary);
  background: var(--at-tint-sky);
}

.upload-dropzone--disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.upload-dropzone__input {
  display: none;
}

.upload-dropzone__icon {
  color: var(--at-color-primary);
}

.upload-dropzone__title {
  font-size: var(--at-font-lg);
  font-weight: 600;
}

.upload-dropzone__hint {
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
  text-align: center;
}
</style>
