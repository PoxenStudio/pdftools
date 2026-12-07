import { request, requestText } from './client'
import type {
  ToolCatalogResponse,
  ToolStatus,
  ToolTask,
  ToolTaskListResponse,
} from './types'

export interface CreateToolPayload {
  upload_id?: string
  file_index?: number
  options: Record<string, unknown>
}

export interface ListToolTasksParams {
  status?: ToolStatus | 'all'
  page?: number
  pageSize?: number
  signal?: AbortSignal
}

export function listTools(signal?: AbortSignal): Promise<ToolCatalogResponse> {
  return request<ToolCatalogResponse>('/tools', { signal })
}

export function listToolTasks(params: ListToolTasksParams = {}): Promise<ToolTaskListResponse> {
  const query = new URLSearchParams()
  if (params.status && params.status !== 'all') {
    query.set('status', params.status)
  }
  query.set('page', String(params.page ?? 1))
  query.set('page_size', String(params.pageSize ?? 20))
  return request<ToolTaskListResponse>(`/tools/tasks?${query.toString()}`, { signal: params.signal })
}

export function getToolTask(taskId: string, signal?: AbortSignal): Promise<ToolTask> {
  return request<ToolTask>(`/tools/tasks/${encodeURIComponent(taskId)}`, { signal })
}

export function createToolTask(tool: string, payload: CreateToolPayload): Promise<ToolTask> {
  return request<ToolTask>(`/tools/${encodeURIComponent(tool)}`, {
    method: 'POST',
    body: payload,
  })
}

export function createToolTaskWithFiles(
  tool: string,
  files: File[],
  options: Record<string, unknown>,
  image?: File | null,
): Promise<ToolTask> {
  const form = new FormData()
  for (const file of files) {
    form.append('files', file)
  }
  form.append('options', JSON.stringify(options))
  if (image) {
    form.append('image', image)
  }
  return request<ToolTask>(`/tools/${encodeURIComponent(tool)}`, {
    method: 'POST',
    body: form,
  })
}

export function analyzeWatermark(payload: CreateToolPayload): Promise<ToolTask> {
  return request<ToolTask>('/tools/watermark/analyze', { method: 'POST', body: payload })
}

export function removeWatermark(payload: CreateToolPayload): Promise<ToolTask> {
  return request<ToolTask>('/tools/watermark/remove', { method: 'POST', body: payload })
}

export function cancelToolTask(taskId: string): Promise<ToolTask> {
  return request<ToolTask>(`/tools/tasks/${encodeURIComponent(taskId)}/cancel`, { method: 'POST' })
}

export function retryToolTask(taskId: string): Promise<ToolTask> {
  return request<ToolTask>(`/tools/tasks/${encodeURIComponent(taskId)}/retry`, { method: 'POST' })
}

export function deleteToolTask(taskId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/tools/tasks/${encodeURIComponent(taskId)}`, {
    method: 'DELETE',
  })
}

export function getToolTaskLog(taskId: string, tail = 200, signal?: AbortSignal): Promise<string> {
  return requestText(`/tools/tasks/${encodeURIComponent(taskId)}/log?tail=${tail}`, { signal })
}

export function toolDownloadUrl(taskId: string): string {
  return `/api/tools/tasks/${encodeURIComponent(taskId)}/download`
}

export function toolPreviewUrl(taskId: string, page: number): string {
  return `/api/tools/tasks/${encodeURIComponent(taskId)}/preview/${page}`
}
