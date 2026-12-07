export class ApiError extends Error {
  readonly status: number
  readonly code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'DELETE'
  body?: unknown
  headers?: Record<string, string>
  signal?: AbortSignal
}

interface ErrorPayload {
  error?: {
    code?: string
    message?: string
  }
}

function isFormData(value: unknown): value is FormData {
  return typeof FormData !== 'undefined' && value instanceof FormData
}

async function parseError(response: Response): Promise<ApiError> {
  let code = 'request_failed'
  let message = `请求失败（HTTP ${response.status}）`
  try {
    const payload = (await response.json()) as ErrorPayload
    if (payload.error?.code) {
      code = payload.error.code
    }
    if (payload.error?.message) {
      message = payload.error.message
    }
  } catch {
    const text = await response.text().catch(() => '')
    if (text) {
      message = text.slice(0, 300)
    }
  }
  return new ApiError(response.status, code, message)
}

export async function request<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { ...(options.headers ?? {}) }
  let body: BodyInit | undefined
  if (isFormData(options.body)) {
    body = options.body
  } else if (options.body !== undefined) {
    headers['Content-Type'] = 'application/json'
    body = JSON.stringify(options.body)
  }

  let response: Response
  try {
    response = await fetch(`/api${path}`, {
      method: options.method ?? 'GET',
      headers,
      body,
      signal: options.signal,
    })
  } catch {
    throw new ApiError(0, 'network_error', '无法连接后端服务，请确认服务已启动')
  }

  if (!response.ok) {
    throw await parseError(response)
  }
  if (response.status === 204) {
    return undefined as T
  }
  const text = await response.text()
  if (!text) {
    return undefined as T
  }
  try {
    return JSON.parse(text) as T
  } catch {
    return text as unknown as T
  }
}

export async function requestText(path: string, options: RequestOptions = {}): Promise<string> {
  const text = await request<unknown>(path, options)
  return typeof text === 'string' ? text : JSON.stringify(text)
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    return error.message
  }
  if (error instanceof Error) {
    return error.message
  }
  return String(error)
}
