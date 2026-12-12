export type JobStatus = 'queued' | 'running' | 'canceling' | 'succeeded' | 'partial' | 'failed' | 'canceled'

export type EngineName =
  | 'auto'
  | 'docling'
  | 'mineru'
  | 'paddleocr'
  | 'paddleocr-structure'
  | 'openai'
  | 'deepseek-ocr'

export type ChapterSplit = 'auto' | 'heading' | 'regex' | 'fixed'

export type HeaderFooterMode = 'auto' | 'strip' | 'keep'

export type MirrorName = 'auto' | 'modelscope' | 'hf-mirror' | 'huggingface' | 'custom'

export type LangName = 'zh' | 'en'

export interface UploadFileInfo {
  name: string
  size: number
  pages: number
  encrypted: boolean
}

export interface UploadSession {
  schema_version: number
  id: string
  status: 'uploaded' | 'consumed' | 'expired'
  created_at: string
  expires_at: string
  files: UploadFileInfo[]
}

export interface JobOptions {
  dpi: number
  lang: LangName
  toc_depth: number
  allow_remote: boolean
  chapter_split: ChapterSplit
  fixed_chapter_pages: number
  page_header_footer: HeaderFooterMode
  skip_pages: string
  drop_pages: string
  max_pages: number
  no_images: boolean
  no_tables: boolean
  formula: boolean
}

export interface JobOptionsInput extends JobOptions {
  engine: EngineName
}

export interface JobMetadata {
  title: string
  author: string
  publisher: string
  date: string
  description: string
}

export interface JobStats {
  chars: number
  tables: number
  images: number
  failed: number
}

export interface JobProgress {
  total: number
  done: number
  percent: number
}

export interface JobResult {
  epub: string | null
  report: string | null
}

export interface Job {
  schema_version: number
  id: string
  file_name: string
  file_size: number
  status: JobStatus
  engine: EngineName
  options: JobOptions
  metadata: JobMetadata
  progress: JobProgress
  stats: JobStats
  failed_pages: number[]
  fallback_pages: number[]
  warnings: string[]
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  result: JobResult
}

export interface JobListResponse {
  items: Job[]
  total: number
  page: number
  page_size: number
}

export interface PagePreview {
  page: number
  status: string
  engine: string
  html: string
  image_url: string
}

export interface HardwareInfo {
  machine: string
  system: string
  cpu_count: number
  memory_total: number
  memory_available: number
  gpu: boolean
}

export interface DiskUsage {
  total: number
  used: number
  free: number
}

export interface ModelDirStatus {
  path: string
  exists: boolean
  writable: boolean
}

export interface QueueSummary {
  pending: number
  running: string | null
  limit: number
  total: number
}

export interface RemoteStatus {
  openai_configured: boolean
  deepseek_ocr_configured: boolean
}

export interface Capabilities {
  version: string
  platform: HardwareInfo
  engines: Record<string, boolean>
  model_dir: ModelDirStatus
  data_dir: {
    path: string
    disk: DiskUsage
    low_space: boolean
  }
  queue: QueueSummary
  remote: RemoteStatus
}

export interface OpenAISettings {
  base_url: string
  model: string
  api_key_configured: boolean
  concurrency: number
  timeout_sec: number
}

export interface DeepSeekSettings {
  base_url: string
  api_key_configured: boolean
  purpose: 'text_recognition' | 'rich_layout_recognition'
}

export interface Settings {
  schema_version: number
  default_engine: EngineName
  allow_remote: boolean
  openai: OpenAISettings
  deepseek_ocr: DeepSeekSettings
  mirror: MirrorName
  mirror_url: string
  auto_download: boolean
  cleanup_hour: number
}

export interface OpenAIUpdate {
  base_url?: string
  model?: string
  api_key?: string
  clear_api_key?: boolean
  concurrency?: number
  timeout_sec?: number
}

export interface DeepSeekUpdate {
  base_url?: string
  api_key?: string
  clear_api_key?: boolean
  purpose?: 'text_recognition' | 'rich_layout_recognition'
}

export interface SettingsUpdate {
  default_engine?: EngineName
  allow_remote?: boolean
  openai?: OpenAIUpdate
  deepseek_ocr?: DeepSeekUpdate
  mirror?: MirrorName
  mirror_url?: string
  auto_download?: boolean
  cleanup_hour?: number
}

export interface CleanupResult {
  jobs: number
  uploads: number
  tools: number
}

export interface ModelFileInfo {
  name: string
  size: number
  path: string
}

export interface ModelItem {
  id: string
  engine: EngineName
  label: string
  license: string
  size: number
  installed: boolean
  files: ModelFileInfo[]
}

export type DownloadStatus = 'running' | 'completed' | 'failed' | 'canceled'

export interface DownloadTask {
  id: string
  status: DownloadStatus
  models: string[]
  mirror: MirrorName
  files_total: number
  files_done: number
  done_bytes: number
  total_bytes: number
  percent: number
  speed_bytes: number
  current_model: string | null
  current_file: string | null
  error: string | null
  started_at: string
  finished_at: string | null
}

export interface DownloadStart {
  models: string[]
  mirror?: MirrorName
  mirror_url?: string
}

export interface ModelsResponse {
  items: ModelItem[]
  mirrors: MirrorName[]
  mirror: MirrorName
  auto_download: boolean
  available: boolean
  download?: DownloadTask | null
  message?: string
}

export interface RemoteTestResponse {
  ok: boolean
  provider: string
  elapsed_ms: number
}

export type ReportData = Record<string, unknown>

export type ToolStatus = 'queued' | 'running' | 'canceling' | 'succeeded' | 'failed' | 'canceled'

export type ToolFieldType =
  | 'page_range'
  | 'enum'
  | 'int'
  | 'float'
  | 'bool'
  | 'string'
  | 'string[]'
  | 'rect[]'
  | 'file'

export interface ToolField {
  name: string
  type: ToolFieldType
  label: string
  required: boolean
  default?: unknown
  values?: string[]
  min?: number
  max?: number
  hint?: string
}

export interface ToolSpec {
  id: string
  name: string
  description: string
  category: string
  icon: string
  engine: string
  input: { kind: 'pdf' | 'image'; min: number; max: number }
  output_kind: string
  fields: ToolField[]
  note: string
}

export interface ToolCatalogResponse {
  items: ToolSpec[]
  pdfcpu: { available: boolean; binary: string }
  watermark_keywords: string[]
  limits: { max_upload_mb: number; queue_size: number; timeout_sec: number }
}

export interface ToolTaskInputFile {
  name: string
  size: number
  pages: number
  encrypted: boolean
}

export interface ToolTaskProgress {
  done: number
  total: number
  percent: number
}

export interface ToolTaskResult {
  file: string
  size: number
  download_name?: string
  pages?: number | null
  images?: number
  redactions?: number
  [key: string]: unknown
}

export interface ToolWatermarkCandidate {
  id: string
  type: 'annotation' | 'layer' | 'text'
  label: string
  rect?: number[]
  xref?: number
  selected: boolean
}

export interface ToolWatermarkPage {
  page: number
  width?: number
  height?: number
  preview?: string
  candidates: ToolWatermarkCandidate[]
}

export interface ToolWatermarkAnalysis {
  schema_version: number
  tool: string
  page_count: number
  analyzed_pages: number
  truncated: boolean
  keywords: string[]
  ocgs: Array<{ xref: number; name: string }>
  pages: ToolWatermarkPage[]
}

export interface ToolTask {
  schema_version: number
  id: string
  tool: string
  name: string
  status: ToolStatus
  input: { files: ToolTaskInputFile[] }
  options: Record<string, unknown>
  has_password: boolean
  progress: ToolTaskProgress
  result: ToolTaskResult | null
  analysis: ToolWatermarkAnalysis | null
  error: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  timeout_sec: number
  download_name: string
  source_upload_id: string | null
}

export interface ToolTaskListResponse {
  items: ToolTask[]
  total: number
  page: number
  page_size: number
}
