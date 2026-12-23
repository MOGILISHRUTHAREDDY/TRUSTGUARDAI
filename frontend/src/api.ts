import type { AnalysisKind } from './navigation'

export interface Feature { feature: string; contribution: number }
export interface Module {
  modality: string
  probability: number | null
  version: string | null
  model: string | null
  status: string
  explanation: Feature[]
  explanation_method?: string | null
  explanation_baseline?: number | null
  explanation_margin?: number | null
  explanation_remainder?: number | null
  benchmark_confidence?: { test_count: number; ece: number; brier: number } | null
  characteristics?: Record<string, number>
}
interface Evidence {
  title: string
  url: string
  published_at: string | null
  excerpt: string
  relation: string
  similarity: number | null
  publisher?: string | null
}
export interface Analysis {
  id: string
  kind: AnalysisKind
  created_at: string
  risk: { score: number | null; level: string; method: string; uncertainty: string; thresholds?: { review: number; high: number } | null }
  modules: Module[]
  indicators: { label: string; match: string; source: string }[]
  precautions: string[]
  limitations: string[]
  notices?: { code: string; message: string }[]
  text_model_dataset?: 'sms' | 'email' | null
  ocr?: {
    text: string
    confidence: number | null
    width: number
    height: number
    regions: { text: string; box: [number, number, number, number]; confidence: number; suspicious: boolean }[]
    qr_count: number
    qr_urls?: string[]
  } | null
  fact?: { state: string; claims: { text: string; state: string; evidence: Evidence[] }[] } | null
}

export interface Readiness {
  ready: boolean
  status: 'ready' | 'degraded'
  profile: 'lean' | 'full'
  models: { sms: string | null; urls: string | null; email?: string | null }
  available?: Record<'sms' | 'email' | 'urls', string[]>
  missing_models: Record<'sms' | 'email' | 'urls', string[]>
  ocr: boolean
  ocr_status: 'checking' | 'ready' | 'unavailable'
  email_mode: 'email' | 'sms_fallback' | 'rules_only'
  max_image_bytes: number
}

export interface Evaluation {
  version?: string
  name: string
  accuracy: number | null
  precision: number | null
  recall: number | null
  f1: number | null
  roc_auc: number | null
  pr_auc: number | null
  fpr: number | null
  fnr: number | null
  ece: number | null
  brier: number | null
  confusion_matrix: number[][]
  per_class: Record<string, Record<string, number>>
  calibration: Record<string, number>[]
  errors: { case: string; test_row: number; probability: number }[]
  train_seconds: number | null
  latency_ms_p50: number | null
  latency_ms_p95: number | null
}
export interface Manifest {
  version: string
  split_sha256?: string
  dataset_sha256: string
  protocol: string
  size: number
  positives: number
  split: Record<string, { count: number; positive: number; groups: number } | number>
  models: Evaluation[]
}

const unavailable = 'The analysis service is temporarily unavailable. Try again shortly.'
const analysisTimeout = 'The analysis took too long. Try again with a shorter submission or a smaller image.'
const uploadTimeout = 'The upload took too long. Check your connection or choose a smaller file.'
const errorMessages = new Map([
  ['workers_busy', 'All analysis workers are busy. Wait a moment and try again.'],
  ['screenshot_unavailable', 'Screenshot processing is temporarily unavailable. Try again shortly.'],
  ['analysis_timeout', analysisTimeout],
  ['upload_timeout', uploadTimeout],
  ['input_too_long', 'This input is too long. Shorten it and try again.'],
  ['invalid_url', 'Enter a valid HTTP or HTTPS URL. You can also enter a hostname such as example.com.'],
  ['empty_image', 'Choose a screenshot that contains an image.'],
  ['invalid_image', 'The screenshot could not be read. Check its format and dimensions, then try again.'],
])

async function request<T>(path: string, options?: RequestInit): Promise<T> {
  let result: Response
  try {
    result = await fetch('/api/v1' + path, options)
  } catch {
    throw new Error('The analysis service could not be reached. Check the connection and try again.')
  }
  if (!result.ok) {
    const error = await result.json().catch(() => null)
    const message = typeof error?.code === 'string' ? errorMessages.get(error.code) : undefined
    const messages: Record<number, string> = {
      408: uploadTimeout,
      413: 'This submission exceeds the service size limit.',
      415: 'The file must be a supported PNG, JPEG, or WebP image.',
      422: 'Check the submission and try again.',
      429: 'The request limit was reached. Wait a moment and try again.',
      500: unavailable,
      502: unavailable,
      503: unavailable,
      504: analysisTimeout,
    }
    throw new Error(message ?? messages[result.status] ?? 'The service returned an error. Please try again.')
  }
  return result.json() as Promise<T>
}

export function submit(kind: AnalysisKind, value: string | File) {
  if (typeof value !== 'string') {
    const body = new FormData()
    body.set('file', value)
    return request<Analysis>('/analyze/' + kind, { method: 'POST', body })
  }
  const body = JSON.stringify(kind === 'url' ? { url: value.trim() } : { text: value.trim() })
  return request<Analysis>('/analyze/' + kind, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body })
}

export const readiness = () => request<Readiness>('/readiness')
export const evaluations = () => request<{ benchmarks: Record<'sms' | 'email' | 'urls', Manifest | null> }>('/models/evaluations')
