import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'
import type { Analysis } from './api'

type Theme = 'light' | 'dark'
type SessionResult = { analysis: Analysis; image?: File }
export type HistoryEntry = { id: string; kind: Analysis['kind']; created_at: string; level: string; score: number | null; state?: string }

function read<T>(key: string, fallback: T): T {
  try {
    const value = localStorage.getItem('truthlens.' + key)
    return value === null ? fallback : JSON.parse(value) as T
  } catch {
    return fallback
  }
}

function write(key: string, value: unknown) {
  try {
    if (value === null) localStorage.removeItem('truthlens.' + key)
    else localStorage.setItem('truthlens.' + key, JSON.stringify(value))
  } catch {
    // The current session is still usable when browser storage is disabled.
  }
}

export function report(analysis: Analysis) {
  return {
    format: 'truthlens-redacted-report-v1',
    id: analysis.id,
    kind: analysis.kind,
    created_at: analysis.created_at,
    risk: analysis.risk,
    modules: analysis.modules.map(({ modality, probability, version, model, status, explanation_method }) => ({ modality, probability, version, model, status, explanation_method })),
    indicators: [...new Set(analysis.indicators.map(({ label }) => label))],
    precautions: analysis.precautions,
    limitations: analysis.limitations,
    ...(analysis.notices?.length && { notices: analysis.notices }),
    ...(analysis.text_model_dataset && { text_model_dataset: analysis.text_model_dataset }),
    ...(analysis.ocr && { ocr: { confidence: analysis.ocr.confidence, qr_count: analysis.ocr.qr_count } }),
    ...(analysis.fact && { fact: { state: analysis.fact.state, claims: analysis.fact.claims.map(({ state, evidence }) => ({ state, evidence_count: evidence.length })) } }),
  }
}

export function downloadReport(analysis: Analysis) {
  const objectURL = URL.createObjectURL(new Blob([JSON.stringify(report(analysis), null, 2)], { type: 'application/json' }))
  const anchor = document.createElement('a')
  anchor.href = objectURL
  anchor.download = 'truthlens-report.json'
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(objectURL), 1000)
}

interface WorkspaceContextValue {
  theme: Theme
  setTheme: (theme: Theme) => void
  historyEnabled: boolean
  setHistoryEnabled: (enabled: boolean) => void
  history: HistoryEntry[]
  forget: (id: string) => void
  clear: () => void
  result: SessionResult | null
  save: (result: SessionResult, retain?: boolean) => void
}

const WorkspaceContext = createContext<WorkspaceContextValue | null>(null)

export function initialTheme(): Theme {
  const preference = read<Theme | null>('theme', null)
  if (preference === 'light' || preference === 'dark') return preference
  return window.matchMedia?.('(prefers-color-scheme: dark)').matches ? 'dark' : 'light'
}

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [theme, setTheme] = useState<Theme>(initialTheme)
  const [historyEnabled, updateHistoryEnabled] = useState(() => read('historyEnabled', false))
  const [history, setHistory] = useState<HistoryEntry[]>(() => read('historyEnabled', false) ? read('history', []) : [])
  const [result, setResult] = useState<SessionResult | null>(null)

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    write('theme', theme)
  }, [theme])

  useEffect(() => {
    write('historyEnabled', historyEnabled)
    write('history', historyEnabled && history.length ? history : null)
  }, [historyEnabled, history])

  function setHistoryEnabled(enabled: boolean) {
    updateHistoryEnabled(enabled)
    if (!enabled) setHistory([])
  }

  function save(entry: SessionResult, retain = true) {
    setResult(entry)
    if (!historyEnabled || !retain) return
    const { id, kind, created_at, risk, fact } = entry.analysis
    setHistory(previous => [{ id, kind, created_at, level: risk.level, score: risk.score, state: fact?.state }, ...previous.filter(item => item.id !== id)].slice(0, 50))
  }

  return <WorkspaceContext.Provider value={{ theme, setTheme, historyEnabled, setHistoryEnabled, history, result, save, forget: id => setHistory(previous => previous.filter(item => item.id !== id)), clear: () => setHistory([]) }}>{children}</WorkspaceContext.Provider>
}

export function useWorkspace() {
  const value = useContext(WorkspaceContext)
  if (!value) throw new Error('Workspace context is required')
  return value
}
