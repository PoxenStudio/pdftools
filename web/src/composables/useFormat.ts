import type { EngineName, MirrorName } from '@/api/types'

const BYTE_UNITS = ['B', 'KB', 'MB', 'GB', 'TB']

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) {
    return '0 B'
  }
  let value = bytes
  let unit = 0
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024
    unit += 1
  }
  const digits = value >= 100 || unit === 0 ? 0 : 1
  return `${value.toFixed(digits)} ${BYTE_UNITS[unit]}`
}

export function formatNumber(value: number): string {
  return new Intl.NumberFormat('zh-CN').format(value)
}

export function formatDateTime(iso: string | null): string {
  if (!iso) {
    return '—'
  }
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) {
    return '—'
  }
  return new Intl.DateTimeFormat('zh-CN', {
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
    hour12: false,
  }).format(date)
}

export function formatDuration(startIso: string | null, endIso: string | null): string {
  if (!startIso) {
    return '—'
  }
  const start = Date.parse(startIso)
  const end = endIso ? Date.parse(endIso) : Date.now()
  if (Number.isNaN(start) || Number.isNaN(end) || end < start) {
    return '—'
  }
  const seconds = Math.floor((end - start) / 1000)
  if (seconds < 60) {
    return `${seconds} 秒`
  }
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  if (minutes < 60) {
    return `${minutes} 分 ${rest} 秒`
  }
  const hours = Math.floor(minutes / 60)
  return `${hours} 时 ${minutes % 60} 分`
}

export const ENGINE_LABELS: Record<EngineName, string> = {
  auto: '自动选择',
  docling: 'Docling',
  mineru: 'MinerU',
  paddleocr: 'PaddleOCR 文字识别',
  'paddleocr-structure': 'PaddleOCR 结构解析',
  openai: 'OpenAI 兼容接口',
  'deepseek-ocr': 'DeepSeek OCR',
}

export const MIRROR_LABELS: Record<MirrorName, string> = {
  auto: '自动',
  modelscope: 'ModelScope',
  'hf-mirror': 'HF 镜像',
  huggingface: 'Hugging Face',
  custom: '自定义',
}
