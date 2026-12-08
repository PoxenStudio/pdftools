<script setup lang="ts">
import { ref } from 'vue'

import AppEmptyState from './AppEmptyState.vue'

const props = withDefaults(
  defineProps<{
    title?: string
    subtitle?: string
    collapsible?: boolean
    defaultCollapsed?: boolean
    loading?: boolean
    bordered?: boolean
    padded?: boolean
    dense?: boolean
  }>(),
  {
    title: '',
    subtitle: '',
    collapsible: false,
    defaultCollapsed: false,
    loading: false,
    bordered: true,
    padded: true,
    dense: false,
  },
)

const emit = defineEmits<{ toggle: [collapsed: boolean] }>()

const collapsed = ref(props.defaultCollapsed)

function toggle(): void {
  if (!props.collapsible) {
    return
  }
  collapsed.value = !collapsed.value
  emit('toggle', collapsed.value)
}
</script>

<template>
  <section
    class="app-panel"
    :class="{ 'app-panel--bordered': bordered, 'app-panel--dense': dense }"
  >
    <header
      v-if="title || subtitle || $slots.header || $slots.actions || collapsible"
      class="app-panel__header"
    >
      <div class="app-panel__heading">
        <slot name="header">
          <button
            v-if="collapsible"
            type="button"
            class="app-panel__toggle"
            :aria-expanded="!collapsed"
            @click="toggle"
          >
            <v-icon :icon="collapsed ? 'mdi-chevron-right' : 'mdi-chevron-down'" size="18" />
            <span class="app-panel__title">{{ title }}</span>
          </button>
          <h2 v-else-if="title" class="app-panel__title">{{ title }}</h2>
          <p v-if="subtitle" class="app-panel__subtitle">{{ subtitle }}</p>
        </slot>
      </div>
      <div v-if="$slots.actions" class="app-panel__actions">
        <slot name="actions" />
      </div>
    </header>
    <div v-if="loading" class="app-panel__loading" aria-live="polite">
      <v-progress-linear indeterminate color="primary" />
    </div>
    <div
      v-if="!collapsed"
      class="app-panel__body"
      :class="{ 'app-panel__body--padded': padded }"
    >
      <slot />
      <AppEmptyState v-if="!$slots.default && $slots.empty" title="暂无内容">
        <slot name="empty" />
      </AppEmptyState>
    </div>
    <footer v-if="!collapsed && $slots.footer" class="app-panel__footer">
      <slot name="footer" />
    </footer>
  </section>
</template>

<style scoped>
.app-panel {
  background: var(--at-bg-surface);
  border-radius: var(--at-radius-lg);
  overflow: hidden;
}

.app-panel--bordered {
  border: 1px solid var(--at-border);
  box-shadow: var(--at-shadow-panel);
}

.app-panel__header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  min-height: 48px;
  padding: var(--at-space-3) var(--at-space-4);
  border-bottom: 1px solid var(--at-border-soft);
}

.app-panel--dense .app-panel__header {
  min-height: 40px;
  padding: var(--at-space-1) var(--at-space-4);
}

.app-panel__heading {
  min-width: 0;
}

.app-panel__title {
  display: block;
  font-size: 18px;
  font-weight: 600;
  line-height: var(--at-line-tight);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.app-panel__subtitle {
  margin-top: var(--at-space-1);
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
}

.app-panel__toggle {
  display: flex;
  align-items: center;
  gap: var(--at-space-2);
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  cursor: pointer;
}

.app-panel__actions {
  display: flex;
  align-items: center;
  gap: var(--at-space-2);
  flex-shrink: 0;
}

.app-panel__body {
  padding: 0;
}

.app-panel__body--padded {
  padding: var(--at-space-4);
}

.app-panel__footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--at-space-2);
  padding: var(--at-space-3) var(--at-space-4);
  border-top: 1px solid var(--at-border-soft);
}
</style>
