import type { ToolStatus } from '@/api/types'
import type { StatusSemantic } from './useJobStatus'

export interface ToolStatusMeta {
  label: string
  semantic: StatusSemantic
}

export const TOOL_STATUS_META: Record<ToolStatus, ToolStatusMeta> = {
  queued: { label: '排队中', semantic: 'neutral' },
  running: { label: '处理中', semantic: 'info' },
  canceling: { label: '取消中', semantic: 'warning' },
  succeeded: { label: '已完成', semantic: 'success' },
  failed: { label: '失败', semantic: 'danger' },
  canceled: { label: '已取消', semantic: 'neutral' },
}

export function toolStatusMeta(status: ToolStatus): ToolStatusMeta {
  return TOOL_STATUS_META[status]
}

export function isToolActive(status: ToolStatus): boolean {
  return status === 'queued' || status === 'running' || status === 'canceling'
}
