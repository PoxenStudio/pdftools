import type { JobStatus } from '@/api/types'

export type StatusSemantic = 'success' | 'warning' | 'danger' | 'info' | 'neutral'

export interface JobStatusMeta {
  label: string
  semantic: StatusSemantic
}

export const JOB_STATUS_META: Record<JobStatus, JobStatusMeta> = {
  queued: { label: '排队中', semantic: 'neutral' },
  running: { label: '转换中', semantic: 'info' },
  canceling: { label: '取消中', semantic: 'warning' },
  succeeded: { label: '已完成', semantic: 'success' },
  partial: { label: '部分完成', semantic: 'warning' },
  failed: { label: '失败', semantic: 'danger' },
  canceled: { label: '已取消', semantic: 'neutral' },
}

export function jobStatusMeta(status: JobStatus): JobStatusMeta {
  return JOB_STATUS_META[status]
}

export function isActiveStatus(status: JobStatus): boolean {
  return status === 'queued' || status === 'running' || status === 'canceling'
}
