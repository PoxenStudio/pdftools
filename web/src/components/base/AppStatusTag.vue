<script setup lang="ts">
import type { StatusSemantic } from '@/composables/useJobStatus'

defineProps<{
  status: StatusSemantic
  label: string
}>()
</script>

<template>
  <span class="app-status-tag" :class="`app-status-tag--${status}`">{{ label }}</span>
</template>

<style scoped>
.app-status-tag {
  display: inline-flex;
  align-items: center;
  padding: 2px var(--at-space-2);
  border-radius: var(--at-radius-sm);
  font-size: var(--at-font-sm);
  font-weight: 600;
  line-height: 1.5;
  white-space: nowrap;
}

.app-status-tag--success {
  background: var(--at-tag-success-bg);
  color: var(--at-color-success);
}

.app-status-tag--warning {
  background: var(--at-tag-warning-bg);
  color: var(--at-color-warning);
}

.app-status-tag--danger {
  background: var(--at-tag-danger-bg);
  color: var(--at-color-danger);
}

.app-status-tag--info {
  background: var(--at-tag-info-bg);
  color: var(--at-color-info);
}

.app-status-tag--neutral {
  background: var(--at-tag-neutral-bg);
  color: var(--at-text-secondary);
}
</style>
