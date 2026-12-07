<script setup lang="ts">
import { computed } from 'vue'

import AppStatusTag from '@/components/base/AppStatusTag.vue'
import { formatDuration, formatNumber } from '@/composables/useFormat'
import { jobStatusMeta } from '@/composables/useJobStatus'
import type { Job } from '@/api/types'

const props = withDefaults(
  defineProps<{
    job: Job
    showStats?: boolean
  }>(),
  {
    showStats: true,
  },
)

const meta = computed(() => jobStatusMeta(props.job.status))
const percent = computed(() => Math.min(100, Math.max(0, props.job.progress.percent)))
const elapsed = computed(() => formatDuration(props.job.started_at, props.job.finished_at))
const pageLabel = computed(() => `${formatNumber(props.job.progress.done)} / ${formatNumber(props.job.progress.total)} 页`)
</script>

<template>
  <div class="job-progress">
    <div class="job-progress__head">
      <div class="job-progress__status">
        <AppStatusTag :status="meta.semantic" :label="meta.label" />
        <span class="job-progress__pages at-num">{{ pageLabel }}</span>
      </div>
      <span class="job-progress__elapsed at-num">已用 {{ elapsed }}</span>
    </div>
    <v-progress-linear
      :model-value="percent"
      height="8"
      rounded
      color="primary"
      bg-color="surface-variant"
    />
    <p v-if="job.status === 'queued'" class="job-progress__hint">队列中，等待前一个任务完成。</p>
    <p v-else-if="job.status === 'canceling'" class="job-progress__hint">正在停止转换进程，请稍候。</p>
    <div v-if="showStats" class="at-stat-grid job-progress__stats">
      <div class="at-stat">
        <p class="at-stat__label">字符数</p>
        <p class="at-stat__value">{{ formatNumber(job.stats.chars) }}</p>
      </div>
      <div class="at-stat">
        <p class="at-stat__label">表格</p>
        <p class="at-stat__value">{{ formatNumber(job.stats.tables) }}</p>
      </div>
      <div class="at-stat">
        <p class="at-stat__label">插图</p>
        <p class="at-stat__value">{{ formatNumber(job.stats.images) }}</p>
      </div>
      <div class="at-stat">
        <p class="at-stat__label">失败页</p>
        <p class="at-stat__value">{{ formatNumber(job.stats.failed) }}</p>
      </div>
    </div>
  </div>
</template>

<style scoped>
.job-progress {
  display: flex;
  flex-direction: column;
  gap: var(--at-space-3);
}

.job-progress__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--at-space-3);
  flex-wrap: wrap;
}

.job-progress__status {
  display: flex;
  align-items: center;
  gap: var(--at-space-2);
}

.job-progress__pages {
  font-size: var(--at-font-md);
  color: var(--at-text-secondary);
}

.job-progress__elapsed {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.job-progress__hint {
  font-size: var(--at-font-sm);
  color: var(--at-text-secondary);
}

.job-progress__stats {
  margin-top: var(--at-space-1);
}
</style>
