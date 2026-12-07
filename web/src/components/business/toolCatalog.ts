export type ToolCategory = 'convert' | 'organize' | 'secure' | 'watermark'

export interface ToolDefinition {
  id: string
  name: string
  description: string
  category: ToolCategory
  icon: string
  available: boolean
  reason?: string
}

export const TOOL_CATEGORIES: Array<{ id: ToolCategory; label: string }> = [
  { id: 'convert', label: '转换' },
  { id: 'organize', label: '整理' },
  { id: 'secure', label: '安全' },
  { id: 'watermark', label: '水印' },
]

export const TOOL_CATALOG: ToolDefinition[] = [
  {
    id: 'convert-epub',
    name: '转 EPUB',
    description: '扫描 PDF 转成可搜索、带目录和插图的 EPUB3。',
    category: 'convert',
    icon: 'mdi-book-open-page-variant-outline',
    available: true,
  },
  {
    id: 'merge',
    name: '合并',
    description: '按顺序合并多个 PDF，保留原书签与页面。',
    category: 'organize',
    icon: 'mdi-set-center',
    available: true,
  },
  {
    id: 'split',
    name: '拆分',
    description: '按页码或区间拆分，输出一个或多个 PDF。',
    category: 'organize',
    icon: 'mdi-content-cut',
    available: true,
  },
  {
    id: 'rotate',
    name: '旋转',
    description: '批量校正页面方向，支持按页或全部旋转。',
    category: 'organize',
    icon: 'mdi-rotate-right',
    available: true,
  },
  {
    id: 'compress',
    name: '压缩',
    description: '降低图像分辨率与体积，尽量保持可读性。',
    category: 'organize',
    icon: 'mdi-archive-arrow-down-outline',
    available: true,
  },
  {
    id: 'page-numbers',
    name: '页码',
    description: '为页面添加或调整页码标注。',
    category: 'organize',
    icon: 'mdi-numeric',
    available: true,
  },
  {
    id: 'metadata',
    name: '元数据',
    description: '读取或修改标题、作者、主题等 PDF 元数据。',
    category: 'organize',
    icon: 'mdi-tag-outline',
    available: true,
  },
  {
    id: 'encrypt',
    name: '加密',
    description: '为 PDF 设置打开密码与权限。',
    category: 'secure',
    icon: 'mdi-lock-outline',
    available: true,
  },
  {
    id: 'decrypt',
    name: '解密',
    description: '移除已知密码的 PDF 保护。',
    category: 'secure',
    icon: 'mdi-lock-open-outline',
    available: true,
  },
  {
    id: 'watermark-add',
    name: '加水印',
    description: '添加文字或图片水印，支持透明度与位置。',
    category: 'watermark',
    icon: 'mdi-watermark',
    available: true,
  },
  {
    id: 'watermark-remove',
    name: '去水印',
    description: '尽力移除扫描件或文本水印，需要先确认授权。',
    category: 'watermark',
    icon: 'mdi-eraser-variant',
    available: true,
  },
  {
    id: 'extract-text',
    name: '文本提取',
    description: '抽取文字层或 OCR 结果，输出 UTF-8 文本。',
    category: 'convert',
    icon: 'mdi-text-box-outline',
    available: true,
  },
  {
    id: 'extract-images',
    name: '图片提取',
    description: '导出 PDF 内嵌图像，按阅读顺序命名。',
    category: 'convert',
    icon: 'mdi-image-multiple-outline',
    available: true,
  },
  {
    id: 'pdf-to-images',
    name: 'PDF 转图片',
    description: '把页面渲染成 PNG/JPEG 并打包下载。',
    category: 'convert',
    icon: 'mdi-image-outline',
    available: true,
  },
  {
    id: 'info',
    name: 'PDF 信息',
    description: '读取页数、加密状态与元数据。',
    category: 'organize',
    icon: 'mdi-information-outline',
    available: true,
  },
]

export const QUICK_TOOL_IDS = ['convert-epub', 'merge', 'compress', 'watermark-remove']

export const QUICK_TOOLS = TOOL_CATALOG.filter((tool) => QUICK_TOOL_IDS.includes(tool.id))

export function findTool(toolId: string | null): ToolDefinition | null {
  if (!toolId) {
    return null
  }
  return TOOL_CATALOG.find((tool) => tool.id === toolId) ?? null
}
