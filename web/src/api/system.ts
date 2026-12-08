import { request } from './client'
import type {
  Capabilities,
  CleanupResult,
  DownloadStart,
  DownloadTask,
  ModelsResponse,
  RemoteTestResponse,
  Settings,
  SettingsUpdate,
} from './types'

export function getCapabilities(signal?: AbortSignal): Promise<Capabilities> {
  return request<Capabilities>('/system/capabilities', { signal })
}

export function getSettings(signal?: AbortSignal): Promise<Settings> {
  return request<Settings>('/system/settings', { signal })
}

export function updateSettings(payload: SettingsUpdate): Promise<Settings> {
  return request<Settings>('/system/settings', { method: 'PUT', body: payload })
}

export function runCleanup(): Promise<CleanupResult> {
  return request<CleanupResult>('/system/cleanup', { method: 'POST' })
}

export function getModels(signal?: AbortSignal): Promise<ModelsResponse> {
  return request<ModelsResponse>('/system/models', { signal })
}

export function startModelDownload(payload: DownloadStart): Promise<DownloadTask> {
  return request<DownloadTask>('/system/models/download', { method: 'POST', body: payload })
}

export function getModelDownload(id: string, signal?: AbortSignal): Promise<DownloadTask> {
  return request<DownloadTask>(`/system/models/download/${id}`, { signal })
}

export function cancelModelDownload(id: string): Promise<DownloadTask> {
  return request<DownloadTask>(`/system/models/download/${id}/cancel`, { method: 'POST' })
}

export function testRemote(provider: 'openai' | 'deepseek-ocr'): Promise<RemoteTestResponse> {
  return request<RemoteTestResponse>('/system/remote-test', {
    method: 'POST',
    body: { provider },
  })
}
