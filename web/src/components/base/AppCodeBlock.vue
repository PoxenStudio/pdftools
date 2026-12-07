<script setup lang="ts">
import { ref } from 'vue'

const props = withDefaults(
  defineProps<{
    code: string
    filename?: string
    maxHeight?: number
    emptyText?: string
  }>(),
  {
    filename: '',
    maxHeight: 420,
    emptyText: '暂无内容',
  },
)

const copied = ref(false)
let resetTimer: number | null = null

async function copy(): Promise<void> {
  try {
    await navigator.clipboard.writeText(props.code)
    copied.value = true
    if (resetTimer !== null) {
      window.clearTimeout(resetTimer)
    }
    resetTimer = window.setTimeout(() => {
      copied.value = false
    }, 2000)
  } catch {
    copied.value = false
  }
}
</script>

<template>
  <div class="app-code">
    <div class="app-code__bar">
      <span class="app-code__name">{{ filename || '内容' }}</span>
      <div class="app-code__actions">
        <slot name="actions" />
        <v-btn
          size="small"
          variant="text"
          :prepend-icon="copied ? 'mdi-check' : 'mdi-content-copy'"
          @click="copy"
        >
          {{ copied ? '已复制' : '复制' }}
        </v-btn>
      </div>
    </div>
    <pre class="app-code__pre" :style="{ maxHeight: `${maxHeight}px` }"><code>{{ code || emptyText }}</code></pre>
  </div>
</template>

<style scoped>
.app-code {
  border: 1px solid var(--at-border);
  border-radius: var(--at-radius-md);
  overflow: hidden;
  background: var(--at-bg-soft);
}

.app-code__bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  padding: var(--at-space-1) var(--at-space-2) var(--at-space-1) var(--at-space-4);
  border-bottom: 1px solid var(--at-border-soft);
  background: var(--at-bg-surface);
}

.app-code__name {
  font-size: var(--at-font-sm);
  font-weight: 600;
  color: var(--at-text-secondary);
}

.app-code__actions {
  display: flex;
  align-items: center;
  gap: var(--at-space-1);
}

.app-code__pre {
  margin: 0;
  padding: var(--at-space-4);
  overflow: auto;
  font-family: var(--at-font-mono);
  font-size: var(--at-font-sm);
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--at-text-primary);
}
</style>
