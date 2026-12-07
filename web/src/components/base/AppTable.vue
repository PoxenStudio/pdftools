<script setup lang="ts" generic="T">
import { computed } from 'vue'

import AppEmptyState from './AppEmptyState.vue'
import AppErrorState from './AppErrorState.vue'

export interface TableColumn {
  key: string
  label: string
  align?: 'left' | 'right' | 'center'
  minWidth?: number
}

const props = withDefaults(
  defineProps<{
    columns: TableColumn[]
    rows: T[]
    rowKey: (row: T) => string
    loading?: boolean
    error?: string | null
    total?: number
    page?: number
    pageSize?: number
    emptyText?: string
  }>(),
  {
    loading: false,
    error: null,
    total: 0,
    page: 1,
    pageSize: 20,
    emptyText: '暂无数据',
  },
)

const emit = defineEmits<{
  'update:page': [value: number]
  retry: []
}>()

const pageCount = computed(() => Math.max(1, Math.ceil(props.total / props.pageSize)))

defineSlots<{
  toolbar?: () => unknown
  empty?: () => unknown
  'row-actions'?: (props: { row: T }) => unknown
  [name: `cell-${string}`]: (props: { row: T; value?: unknown }) => unknown
}>()

function valueOf(row: T, key: string): unknown {
  return (row as Record<string, unknown>)[key]
}

function display(value: unknown): string {
  if (value === null || value === undefined || value === '') {
    return '—'
  }
  return String(value)
}
</script>

<template>
  <div class="app-table">
    <div v-if="$slots.toolbar" class="app-table__toolbar">
      <slot name="toolbar" />
    </div>
    <AppErrorState v-if="error" :message="error" @retry="emit('retry')" />
    <template v-else>
      <div class="app-table__scroll" :aria-busy="loading">
        <table class="app-table__table">
          <thead>
            <tr>
              <th
                v-for="column in columns"
                :key="column.key"
                :style="{ minWidth: `${column.minWidth ?? 96}px`, textAlign: column.align ?? 'left' }"
              >
                {{ column.label }}
              </th>
              <th v-if="$slots['row-actions']" class="app-table__actions-head">操作</th>
            </tr>
          </thead>
          <tbody v-if="loading">
            <tr v-for="n in 3" :key="`skeleton-${n}`">
              <td :colspan="columns.length + ($slots['row-actions'] ? 1 : 0)">
                <div class="app-table__skeleton" />
              </td>
            </tr>
          </tbody>
          <tbody v-else-if="rows.length">
            <tr v-for="row in rows" :key="rowKey(row)">
              <td
                v-for="column in columns"
                :key="column.key"
                :class="{ 'app-table__num': column.align === 'right' }"
                :style="{ textAlign: column.align ?? 'left' }"
              >
                <slot
                  :name="`cell-${column.key}`"
                  :row="row"
                  :value="valueOf(row, column.key)"
                >
                  {{ display(valueOf(row, column.key)) }}
                </slot>
              </td>
              <td v-if="$slots['row-actions']" class="app-table__actions">
                <slot name="row-actions" :row="row" />
              </td>
            </tr>
          </tbody>
        </table>
        <AppEmptyState
          v-if="!loading && !rows.length"
          :title="emptyText"
          description="调整筛选条件，或回到工作台上传新的 PDF。"
        >
          <slot name="empty" />
        </AppEmptyState>
      </div>
      <div v-if="total > pageSize" class="app-table__pager">
        <span class="app-table__total">共 {{ total }} 条</span>
        <v-pagination
          :model-value="page"
          :length="pageCount"
          :total-visible="5"
          density="comfortable"
          @update:model-value="(value: number) => emit('update:page', value)"
        />
      </div>
    </template>
  </div>
</template>

<style scoped>
.app-table__toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  flex-wrap: wrap;
  padding: var(--at-space-3) var(--at-space-4);
  border-bottom: 1px solid var(--at-border-soft);
}

.app-table__scroll {
  overflow-x: auto;
}

.app-table__table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--at-font-md);
}

.app-table__table th {
  padding: var(--at-space-3) var(--at-space-4);
  border-bottom: 1px solid var(--at-border);
  background: var(--at-bg-soft);
  color: var(--at-text-secondary);
  font-size: var(--at-font-sm);
  font-weight: 600;
  white-space: nowrap;
}

.app-table__table td {
  padding: var(--at-space-3) var(--at-space-4);
  border-bottom: 1px solid var(--at-border-soft);
  vertical-align: middle;
}

.app-table__table tbody tr:hover {
  background: var(--at-bg-soft);
}

.app-table__num {
  font-variant-numeric: tabular-nums;
}

.app-table__actions-head,
.app-table__actions {
  width: 1%;
  text-align: right;
  white-space: nowrap;
}

.app-table__skeleton {
  height: 16px;
  border-radius: var(--at-radius-sm);
  background: linear-gradient(90deg, var(--at-border-soft), var(--at-bg-soft), var(--at-border-soft));
  background-size: 200% 100%;
  animation: app-table-shimmer 1.4s ease-in-out infinite;
}

@keyframes app-table-shimmer {
  0% {
    background-position: 200% 0;
  }
  100% {
    background-position: -200% 0;
  }
}

@media (prefers-reduced-motion: reduce) {
  .app-table__skeleton {
    animation: none;
  }
}

.app-table__pager {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  padding: var(--at-space-3) var(--at-space-4);
}

.app-table__total {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}
</style>
