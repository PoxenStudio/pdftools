<script setup lang="ts">
import { computed } from 'vue'

import {
  TOOL_CATALOG,
  TOOL_CATEGORIES,
  type ToolDefinition,
} from './toolCatalog'

const props = withDefaults(
  defineProps<{
    modelValue: string | null
    tools?: ToolDefinition[]
    showGroups?: boolean
    compact?: boolean
  }>(),
  {
    tools: () => TOOL_CATALOG,
    showGroups: true,
    compact: false,
  },
)

const emit = defineEmits<{
  'update:modelValue': [value: string]
  select: [tool: ToolDefinition]
}>()

const groups = computed(() => {
  if (!props.showGroups) {
    return [{ id: 'all', label: '', tools: props.tools }]
  }
  return TOOL_CATEGORIES.map((category) => ({
    id: category.id,
    label: category.label,
    tools: props.tools.filter((tool) => tool.category === category.id),
  })).filter((group) => group.tools.length > 0)
})

function choose(tool: ToolDefinition): void {
  if (tool.available) {
    emit('update:modelValue', tool.id)
  }
  emit('select', tool)
}
</script>

<template>
  <div class="tool-picker" :class="{ 'tool-picker--compact': compact }">
    <div v-for="group in groups" :key="group.id" class="tool-picker__group">
      <p v-if="group.label" class="tool-picker__label">{{ group.label }}</p>
      <div class="tool-picker__grid">
        <button
          v-for="tool in group.tools"
          :key="tool.id"
          type="button"
          class="tool-card"
          :class="{
            'tool-card--active': modelValue === tool.id,
            'tool-card--disabled': !tool.available,
          }"
          :aria-pressed="modelValue === tool.id"
          :aria-disabled="!tool.available"
          @click="choose(tool)"
        >
          <span class="tool-card__top">
            <v-icon :icon="tool.icon" size="22" class="tool-card__icon" />
            <span class="tool-card__name">{{ tool.name }}</span>
            <span v-if="!tool.available" class="tool-card__badge">{{ tool.reason }}</span>
          </span>
          <span v-if="!compact" class="tool-card__desc">{{ tool.description }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.tool-picker {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-4);
}

.tool-picker__group {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-2);
}

.tool-picker__label {
  font-size: var(--at-font-sm);
  font-weight: 600;
  color: var(--at-text-secondary);
}

.tool-picker__grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
  gap: var(--at-space-2);
}

.tool-card {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-1);
  padding: var(--at-space-3);
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  background: var(--at-bg-surface);
  text-align: left;
  cursor: pointer;
  transition: border-color 0.15s ease, background 0.15s ease;
}

.tool-card:hover {
  border-color: var(--at-border-strong);
}

.tool-card--active {
  border-color: var(--at-color-primary);
  background: var(--at-tint-lavender);
}

.tool-card--disabled {
  background: var(--at-bg-soft);
  color: var(--at-text-tertiary);
  cursor: not-allowed;
}

.tool-card--disabled .tool-card__icon {
  color: var(--at-text-muted);
}

.tool-card__top {
  display: flex;
  align-items: center;
  gap: var(--at-space-2);
  min-width: 0;
}

.tool-card__icon {
  color: var(--at-color-primary);
  flex-shrink: 0;
}

.tool-card__name {
  font-size: var(--at-font-md);
  font-weight: 600;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.tool-card__badge {
  margin-left: auto;
  padding: 0 var(--at-space-2);
  border-radius: var(--at-radius-full);
  background: var(--at-tint-gray);
  color: var(--at-text-tertiary);
  font-size: var(--at-font-xs);
  white-space: nowrap;
}

.tool-card__desc {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
  line-height: var(--at-line-normal);
}

.tool-picker--compact .tool-picker__grid {
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
}
</style>
