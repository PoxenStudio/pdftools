import { request } from './client'
import type { UploadSession } from './types'

export function createUpload(files: File[], signal?: AbortSignal): Promise<UploadSession> {
  const form = new FormData()
  for (const file of files) {
    form.append('files', file)
  }
  return request<UploadSession>('/uploads', { method: 'POST', body: form, signal })
}

export function getUpload(uploadId: string, signal?: AbortSignal): Promise<UploadSession> {
  return request<UploadSession>(`/uploads/${encodeURIComponent(uploadId)}`, { signal })
}

export function deleteUpload(uploadId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/uploads/${encodeURIComponent(uploadId)}`, { method: 'DELETE' })
}
