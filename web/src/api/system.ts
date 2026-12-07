import { request } from './client'
import type {
  Capabilities,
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

export function getModels(signal?: AbortSignal): Promise<ModelsResponse> {
  return request<ModelsResponse>('/system/models', { signal })
}

export function testRemote(provider: 'openai' | 'deepseek-ocr'): Promise<RemoteTestResponse> {
  return request<RemoteTestResponse>('/system/remote-test', {
    method: 'POST',
    body: { provider },
  })
}
