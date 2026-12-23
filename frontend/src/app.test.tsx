import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { App } from './App'
import type { Analysis, Readiness } from './api'
import { report } from './workspace'

const analysisFixture = {
  id: 'test-result', kind: 'text', created_at: '2026-01-01T00:00:00Z',
  risk: { score: null, level: 'unavailable', method: 'unavailable', uncertainty: 'Model unavailable' },
  modules: [], indicators: [{ label: 'Request for OTP', match: 'YOUR CODE 123456', source: 'rule' }],
  precautions: ['Contact the sender independently.'], limitations: ['Model unavailable.'],
}
const degradedService: Readiness = {
  ready: false, status: 'degraded', profile: 'lean',
  models: { sms: 'sms-version', urls: 'url-version', email: null },
  missing_models: { sms: [], urls: [], email: ['Logistic Regression', 'Random Forest'] },
  ocr: false, ocr_status: 'unavailable', email_mode: 'sms_fallback', max_image_bytes: 65536,
}

function mount(path: string) {
  localStorage.clear()
  vi.stubGlobal('scrollTo', vi.fn())
  const query = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={query}><MemoryRouter initialEntries={[path]}><App /></MemoryRouter></QueryClientProvider>)
}

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

describe('analysis workflow', () => {
  it('runs a synthetic text example, shows unavailable scores, and leaves history off', async () => {
    const fetcher = vi.fn().mockResolvedValue({
      ok: true, json: async () => analysisFixture,
    })
    vi.stubGlobal('fetch', fetcher)
    mount('/analyze/text')
    await userEvent.click(screen.getByRole('button', { name: /use example/i }))
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    await screen.findByRole('heading', { name: 'Analysis results' })
    expect(screen.getByText('Request for OTP')).toBeTruthy()
    expect(screen.getByText('Score unavailable')).toBeTruthy()
    expect(fetcher.mock.calls[0]?.[0]).toBe('/api/v1/analyze/text')

    await userEvent.click(screen.getByRole('link', { name: 'Analysis history' }))
    expect(screen.getByText('History is off')).toBeTruthy()
    expect(localStorage.getItem('truthlens.history')).toBeNull()
  })

  it('shows authoritative URL validation errors from the API', async () => {
    const fetcher = vi.fn().mockResolvedValue({ ok: false, status: 422, json: async () => ({ code: 'invalid_url' }) })
    vi.stubGlobal('fetch', fetcher)
    mount('/analyze/url')
    await userEvent.type(screen.getByRole('textbox', { name: 'URL to scan' }), 'file:///tmp/file')
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    expect((await screen.findByRole('alert')).textContent).toContain('HTTP or HTTPS')
    expect(fetcher).toHaveBeenCalledWith('/api/v1/analyze/url', expect.objectContaining({
      body: JSON.stringify({ url: 'file:///tmp/file' }),
    }))
  })

  it.each(['example.com', 'https://demo@example.com'])('submits %s unchanged for static URL analysis', async url => {
    const fetcher = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ ...analysisFixture, kind: 'url' }) })
    vi.stubGlobal('fetch', fetcher)
    mount('/analyze/url')
    await userEvent.type(screen.getByRole('textbox', { name: 'URL to scan' }), url)
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    await screen.findByRole('heading', { name: 'Analysis results' })
    expect(fetcher).toHaveBeenCalledWith('/api/v1/analyze/url', expect.objectContaining({
      body: JSON.stringify({ url }),
    }))
  })

  it.each([
    [503, 'workers_busy', 'workers are busy'],
    [503, 'service_unavailable', 'temporarily unavailable'],
    [504, 'analysis_timeout', 'analysis took too long'],
    [408, 'upload_timeout', 'upload took too long'],
    [422, 'invalid_input', 'Check the submission'],
  ])('explains an analysis error (%s %s)', async (status, code, message) => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: false, status, json: async () => ({ code, detail: 'private details' }),
    }))
    mount('/analyze/text')
    await userEvent.click(screen.getByRole('button', { name: /use example/i }))
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    const alert = await screen.findByRole('alert')
    expect(alert.textContent).toContain(message)
    expect(alert.textContent).not.toContain('private details')
  })

  it('allows URL analysis to be retried after an API error', async () => {
    const fetcher = vi.fn()
      .mockResolvedValueOnce({ ok: false, status: 429, json: async () => ({}) })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ ...analysisFixture, kind: 'url' }) })
    vi.stubGlobal('fetch', fetcher)
    mount('/analyze/url')
    await userEvent.click(screen.getByRole('button', { name: /use example/i }))
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    expect((await screen.findByRole('alert')).textContent).toContain('request limit')
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    await screen.findByRole('heading', { name: 'Analysis results' })
    await waitFor(() => expect(fetcher).toHaveBeenCalledTimes(2))
  })
})

describe('analysis privacy and evidence', () => {
  it('omits sensitive input excerpts and feature terms from a redacted report', () => {
    const result: Analysis = {
      ...analysisFixture, kind: 'text',
      modules: [{ modality: 'text', probability: null, version: null, model: null, status: 'unavailable', explanation: [{ feature: 'PRIVATE-TERM', contribution: 0.3 }] }],
    }
    const exported = JSON.stringify(report(result))
    expect(exported).toContain('Request for OTP')
    expect(exported).not.toContain('123456')
    expect(exported).not.toContain('PRIVATE-TERM')
  })

  it('keeps summaries when enabled and removes them when history is disabled', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => analysisFixture }))
    mount('/settings')
    await userEvent.click(screen.getByRole('switch', { name: 'Save analysis summaries' }))
    await userEvent.click(screen.getByRole('link', { name: 'Text analysis' }))
    await userEvent.click(screen.getByRole('button', { name: /use example/i }))
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    await screen.findByRole('heading', { name: 'Analysis results' })
    const saved = localStorage.getItem('truthlens.history') ?? ''
    expect(saved).toContain('test-result')
    expect(saved).not.toContain('123456')
    await userEvent.click(screen.getByRole('link', { name: 'Settings & privacy' }))
    await userEvent.click(screen.getByRole('switch', { name: 'Save analysis summaries' }))
    expect(localStorage.getItem('truthlens.history')).toBeNull()
  })

  it('renders missing evidence as insufficient without displaying the phishing score', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true, json: async () => ({
        ...analysisFixture, kind: 'claim', indicators: [],
        fact: { state: 'insufficient_evidence', claims: [{ text: 'Example claim.', state: 'insufficient_evidence', evidence: [] }] },
      }),
    }))
    mount('/analyze/claim')
    await userEvent.click(screen.getByRole('button', { name: /use example/i }))
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    expect(await screen.findByText('No evidence was returned for this claim.')).toBeTruthy()
    expect(screen.getByRole('heading', { name: 'Insufficient evidence' })).toBeTruthy()
    expect(screen.queryByText('Score unavailable')).toBeNull()
  })
})

describe('unavailable artifacts and invalid uploads', () => {
  it('shows an explicit Not evaluated state when benchmark artifacts are absent', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({
      ok: true, json: async () => ({ benchmarks: { sms: null, urls: null } }),
    }))
    mount('/models')
    expect(await screen.findByRole('heading', { name: 'Not evaluated' })).toBeTruthy()
  })

  it('reports a missing screenshot before sending an upload request', async () => {
    const fetcher = vi.fn().mockResolvedValue({ ok: true, json: async () => degradedService })
    vi.stubGlobal('fetch', fetcher)
    mount('/analyze/screenshot')
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    expect((await screen.findByRole('alert')).textContent).toContain('Select a screenshot')
    expect(fetcher).toHaveBeenCalledExactlyOnceWith('/api/v1/readiness', undefined)
  })

  it('uses the configured screenshot limit and shows the OCR degradation', async () => {
    const fetcher = vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => degradedService })
      .mockResolvedValueOnce({ ok: true, json: async () => ({ ...analysisFixture, kind: 'screenshot' }) })
    vi.stubGlobal('fetch', fetcher)
    mount('/analyze/screenshot')
    expect(await screen.findByText(/Up to 64 KiB/)).toBeTruthy()
    expect(screen.getByText(/English OCR is unavailable/)).toBeTruthy()
    const input = screen.getByLabelText('Screenshot', { exact: true })
    await userEvent.upload(input, new File([new Uint8Array(65537)], 'large.png', { type: 'image/png' }))
    expect((await screen.findByRole('alert')).textContent).toContain('no larger than 64 KiB')
    expect(fetcher).toHaveBeenCalledTimes(1)
    await userEvent.upload(input, new File([new Uint8Array(65536)], 'fits.png', { type: 'image/png' }))
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    await screen.findByRole('heading', { name: 'Analysis results' })
    expect(fetcher).toHaveBeenLastCalledWith('/api/v1/analyze/screenshot', expect.objectContaining({ method: 'POST' }))
  })

  it('shows email fallback before submission and prominently on the result', async () => {
    const message = 'The email model is unavailable. This analysis uses the SMS spam model for eligible text.'
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce({ ok: true, json: async () => degradedService })
      .mockResolvedValueOnce({ ok: true, json: async () => ({
        ...analysisFixture, kind: 'email', text_model_dataset: 'sms',
        notices: [{ code: 'email_sms_fallback', message }],
      }) }))
    mount('/analyze/email')
    expect(await screen.findByText(/SMS spam model will be used/)).toBeTruthy()
    await userEvent.click(screen.getByRole('button', { name: /use example/i }))
    await userEvent.click(screen.getByRole('button', { name: /run analysis/i }))
    expect(await screen.findByRole('heading', { name: 'Limited analysis' })).toBeTruthy()
    expect(screen.getByText(message)).toBeTruthy()
  })

  it('shows required missing models in the system readiness panel', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: true, json: async () => degradedService }))
    mount('/')
    expect(await screen.findByText('Reduced service in the lean profile.')).toBeTruthy()
    expect(screen.getByText(/Required models unavailable: email Logistic Regression/)).toBeTruthy()
    expect(screen.getByText('Email analysis uses the SMS spam model.')).toBeTruthy()
  })
})

it('restores focus to the mobile menu trigger when Escape closes the menu', async () => {
  vi.stubGlobal('requestAnimationFrame', vi.fn())
  mount('/analyze/url')
  const menuTrigger = screen.getByRole('button', { name: 'Open menu' })
  await userEvent.click(menuTrigger)
  expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Close menu' }))
  await userEvent.keyboard('{Escape}')
  expect(screen.queryByRole('dialog', { name: 'Workspace menu' })).toBeNull()
  expect(document.activeElement).toBe(menuTrigger)
})
