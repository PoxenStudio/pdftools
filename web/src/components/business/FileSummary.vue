<script setup lang="ts">
import { formatBytes, formatNumber } from '@/composables/useFormat'
import type { UploadFileInfo } from '@/api/types'

withDefaults(
  defineProps<{
    files: UploadFileInfo[]
    selectedIndex?: number
    selectable?: boolean
  }>(),
  {
    selectedIndex: 0,
    selectable: false,
  },
)

const emit = defineEmits<{ select: [index: number] }>()
</script>

<template>
  <div class="file-summary">
    <component
      :is="selectable ? 'button' : 'div'"
      v-for="(file, index) in files"
      :key="`${file.name}-${index}`"
      :type="selectable ? 'button' : undefined"
      class="file-summary__item"
      :class="{
        'file-summary__item--active': selectable && index === selectedIndex,
        'file-summary__item--static': !selectable,
      }"
      :aria-pressed="selectable ? index === selectedIndex : undefined"
      @click="selectable && emit('select', index)"
    >
      <v-icon
        icon="mdi-file-pdf-box"
        size="22"
        class="file-summary__icon"
      />
      <span class="file-summary__main">
        <span class="file-summary__name" :title="file.name">{{ file.name }}</span>
        <span class="file-summary__meta">
          {{ formatNumber(file.pages) }} 页 · {{ formatBytes(file.size) }}
        </span>
        <span v-if="file.encrypted" class="file-summary__warn">加密 PDF，需先解密</span>
      </span>
    </component>
  </div>
</template>

<style scoped>
.file-summary {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
}

.file-summary__item {
  display: flex;
  align-items: flex-start;
  gap: var(--at-space-2);
  width: 100%;
  padding: var(--at-space-3);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-bg-surface);
  text-align: left;
  cursor: pointer;
}

.file-summary__item--static {
  cursor: default;
}

.file-summary__item--active {
  border-color: var(--at-color-primary);
  background: var(--at-tint-lavender);
}

.file-summary__icon {
  color: var(--at-color-danger);
  flex-shrink: 0;
}

.file-summary__main {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.file-summary__name {
  font-size: var(--at-font-md);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.file-summary__meta {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
  font-variant-numeric: tabular-nums;
}

.file-summary__warn {
  margin-top: var(--at-space-1);
  font-size: var(--at-font-xs);
  color: var(--at-text-warning);
}
</style>
