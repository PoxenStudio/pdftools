import type { Capabilities, EngineName } from '@/api/types'

export interface EngineOption {
  title: string
  value: EngineName
  hint: string
  disabled: boolean
}

const REMOTE_ENGINES: EngineName[] = ['openai', 'deepseek-ocr']

export function engineOptions(capabilities: Capabilities | null): EngineOption[] {
  const engines = capabilities?.engines ?? {}
  const localReady = Boolean(
    engines.docling || engines.mineru || engines.paddleocr || engines['paddleocr-structure'],
  )
  return [
    {
      title: '自动选择',
      value: 'auto',
      hint: localReady ? '按硬件与配置自动选择引擎' : '本地引擎不可用，将走远程接口',
      disabled: false,
    },
    {
      title: 'Docling',
      value: 'docling',
      hint: engines.docling ? '已安装' : '未安装或模型缺失',
      disabled: !engines.docling,
    },
    {
      title: 'MinerU',
      value: 'mineru',
      hint: engines.mineru ? '已安装' : '未安装',
      disabled: !engines.mineru,
    },
    {
      title: 'PaddleOCR 文字识别',
      value: 'paddleocr',
      hint: engines.paddleocr ? '已安装' : '未安装或模型缺失',
      disabled: !engines.paddleocr,
    },
    {
      title: 'PaddleOCR 结构解析',
      value: 'paddleocr-structure',
      hint: engines['paddleocr-structure'] ? '已安装' : '未安装或模型缺失',
      disabled: !engines['paddleocr-structure'],
    },
    {
      title: 'OpenAI 兼容接口',
      value: 'openai',
      hint: engines.openai ? '已配置' : '未完成接口配置',
      disabled: !engines.openai,
    },
    {
      title: 'DeepSeek OCR',
      value: 'deepseek-ocr',
      hint: engines['deepseek-ocr'] ? '已配置' : '未配置 API Key',
      disabled: !engines['deepseek-ocr'],
    },
  ]
}

export function isRemoteEngine(engine: EngineName): boolean {
  return REMOTE_ENGINES.includes(engine)
}

export function engineIssue(
  engine: EngineName,
  capabilities: Capabilities | null,
  allowRemote: boolean,
): string | null {
  if (!capabilities) {
    return null
  }
  if (engine !== 'auto' && !capabilities.engines[engine]) {
    return engine === 'openai' || engine === 'deepseek-ocr'
      ? '该接口尚未配置，请先到系统设置填写地址与 API Key'
      : '该引擎未安装或模型缺失，请先到系统页面检查模型目录'
  }
  const localReady = Boolean(
    capabilities.engines.docling ||
      capabilities.engines.mineru ||
      capabilities.engines.paddleocr ||
      capabilities.engines['paddleocr-structure'],
  )
  const remoteEffective = isRemoteEngine(engine) || (engine === 'auto' && !localReady)
  if (remoteEffective && !allowRemote) {
    return '该引擎会把页面图发送到远程接口，请先开启隐私开关'
  }
  return null
}
