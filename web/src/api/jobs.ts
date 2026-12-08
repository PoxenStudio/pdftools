import { request, requestText } from './client'
import type {
  Job,
  JobListResponse,
  JobMetadata,
  JobOptionsInput,
  JobStatus,
  PagePreview,
  ReportData,
} from './types'

export interface ListJobsParams {
  status?: JobStatus | 'all'
  q?: string
  page?: number
  pageSize?: number
  signal?: AbortSignal
}

export interface CreateJobPayload {
  upload_id: string
  file_index: number
  options: JobOptionsInput
  metadata: JobMetadata
}

export function listJobs(params: ListJobsParams = {}): Promise<JobListResponse> {
  const query = new URLSearchParams()
  if (params.status && params.status !== 'all') {
    query.set('status', params.status)
  }
  if (params.q) {
    query.set('q', params.q)
  }
  query.set('page', String(params.page ?? 1))
  query.set('page_size', String(params.pageSize ?? 20))
  return request<JobListResponse>(`/jobs?${query.toString()}`, { signal: params.signal })
}

export function getJob(jobId: string, signal?: AbortSignal): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}`, { signal })
}

export function createJob(payload: CreateJobPayload): Promise<Job> {
  return request<Job>('/jobs', { method: 'POST', body: payload })
}

export function cancelJob(jobId: string): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}/cancel`, { method: 'POST' })
}

export function retryJob(
  jobId: string,
  options?: { skip_pages?: string; drop_pages?: string; max_pages?: number; formula?: boolean },
): Promise<Job> {
  return request<Job>(`/jobs/${encodeURIComponent(jobId)}/retry`, {
    method: 'POST',
    body: options ?? {},
  })
}

export function deleteJob(jobId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/jobs/${encodeURIComponent(jobId)}`, { method: 'DELETE' })
}

export function getPage(jobId: string, page: number, signal?: AbortSignal): Promise<PagePreview> {
  return request<PagePreview>(`/jobs/${encodeURIComponent(jobId)}/pages/${page}`, { signal })
}

export function getReport(jobId: string, signal?: AbortSignal): Promise<ReportData> {
  return request<ReportData>(`/jobs/${encodeURIComponent(jobId)}/report`, { signal })
}

export function getLog(jobId: string, tail = 200, signal?: AbortSignal): Promise<string> {
  return requestText(`/jobs/${encodeURIComponent(jobId)}/log?tail=${tail}`, { signal })
}

export function downloadUrl(jobId: string): string {
  return `/api/jobs/${encodeURIComponent(jobId)}/download`
}

export function reportUrl(jobId: string): string {
  return `/api/jobs/${encodeURIComponent(jobId)}/report`
}

export function logUrl(jobId: string): string {
  return `/api/jobs/${encodeURIComponent(jobId)}/log?tail=2000`
}
