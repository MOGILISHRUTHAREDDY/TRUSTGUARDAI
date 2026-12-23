import { ArrowLeft, ArrowUpRight, AudioLines, Download, FileSearch, ShieldCheck } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import type { Analysis } from '../api'
import { Empty, Heading, Skeleton, Status, dateTime, humanize, percent } from '../components/common'
import { Button, Card } from '../components/ui/primitives'
import { tools } from '../navigation'
import { downloadReport, useWorkspace } from '../workspace'

const Attribution = lazy(() => import('../components/Attribution'))

export function tone(level: string) {
  if (level === 'high' || level === 'contradicted') return 'danger'
  if (level === 'review' || level === 'conflicting' || level === 'conflicting_evidence') return 'warning'
  return level === 'low' || level === 'supported' ? 'success' : 'neutral'
}

export function factLabel(state: string) {
  const labels: Record<string, string> = {
    supported: 'Supported by available evidence',
    contradicted: 'Contradicted by available evidence',
    conflicting: 'Conflicting evidence',
    conflicting_evidence: 'Conflicting evidence',
    insufficient: 'Insufficient evidence',
    insufficient_evidence: 'Insufficient evidence',
    unable: 'Unable to verify',
    unable_to_verify: 'Unable to verify',
  }
  return labels[state] ?? humanize(state)
}

function safeSource(value: string): string | null {
  try {
    const url = new URL(value)
    return ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password ? url.href : null
  } catch {
    return null
  }
}

function publicationDate(value: string | null) {
  if (!value) return 'Publication date unavailable'
  if (/^\d{4}$/.test(value)) return value
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Publication date unavailable'
  if (/^\d{4}-\d{2}$/.test(value)) return date.toLocaleDateString(undefined, { year: 'numeric', month: 'long', timeZone: 'UTC' })
  return date.toLocaleDateString(undefined, { timeZone: 'UTC' })
}

function Evidence({ fact }: { fact: NonNullable<Analysis['fact']> }) {
  return <Card className="result-card">
    <h2>Supporting evidence</h2>
    <p>Inspect the available sources and how they relate to each claim.</p>
    {fact.claims.length ? fact.claims.map((claim, index) => <article className="claim" key={index}>
      <h3>{claim.text}</h3><Status tone={tone(claim.state)}>{factLabel(claim.state)}</Status>
      {claim.evidence.length ? claim.evidence.map((source, evidenceIndex) => {
        const href = safeSource(source.url)
        return <article className="source-card" key={source.url + evidenceIndex}>
          <div className="source-title">{href ? <a href={href} target="_blank" rel="noopener noreferrer">{source.title}<ArrowUpRight size={15} /></a> : <b>{source.title}</b>}</div>
          <p className="source-metadata">{[source.publisher, publicationDate(source.published_at), humanize(source.relation), source.similarity != null && 'Relevance ' + percent(source.similarity, 1)].filter(Boolean).join(' · ')}</p>
          <blockquote>{source.excerpt}</blockquote>
        </article>
      }) : <p className="empty-copy">No evidence was returned for this claim.</p>}
    </article>) : <p className="empty-copy">No verifiable claims were extracted from this submission.</p>}
  </Card>
}

function OCR({ data, image }: { data: NonNullable<Analysis['ocr']>; image?: File }) {
  const [preview, setPreview] = useState<string>()
  useEffect(() => {
    if (!image) return
    const url = URL.createObjectURL(image)
    setPreview(url)
    return () => URL.revokeObjectURL(url)
  }, [image])

  return <Card className="result-card">
    <h2>Screenshot inspection</h2>
    <p>OCR confidence {percent(data.confidence, 1)} · {data.qr_count} QR {data.qr_count === 1 ? 'code' : 'codes'} detected</p>
    {data.confidence !== null && <meter min={0} max={1} low={0.45} high={0.75} optimum={1} value={data.confidence} aria-label="OCR engine confidence" />}
    {preview && data.width > 0 && data.height > 0 && <div className="ocr-preview">
      <img src={preview} alt="Uploaded screenshot" />
      {data.regions.filter(region => region.suspicious).map(({ box: [x, y, w, h] }, index) => <span key={index} className="ocr-box" style={{ left: percent(x / data.width, 4), top: percent(y / data.height, 4), width: percent(w / data.width, 4), height: percent(h / data.height, 4) }} />)}
    </div>}
    {!!data.qr_urls?.length && <details><summary>Decoded QR URLs</summary><ul className="check-list">{data.qr_urls.map(url => <li key={url}><code>{url}</code></li>)}</ul></details>}
    <details open><summary>Extracted text</summary><pre className="ocr-text">{data.text || 'No text was extracted.'}</pre></details>
    {!!data.regions.filter(region => region.suspicious).length && <details><summary>Highlighted regions</summary><ul className="check-list">{data.regions.filter(region => region.suspicious).map((region, index) => <li key={index}>{region.text} · OCR confidence {percent(region.confidence, 1)}</li>)}</ul></details>}
  </Card>
}

export function Results() {
  const { id } = useParams()
  const { state } = useLocation()
  const { result } = useWorkspace()
  if (!result || (id && result.analysis.id !== id)) return <>
    <Heading title="Analysis results" description="Review the latest analysis from this session." />
    <Card><Empty icon={FileSearch} title="Result unavailable" description="Detailed results live in the current workspace session. Run an analysis to generate a new report." action={<Button asChild><Link to="/analyze/text">Start an analysis</Link></Button>} /></Card>
  </>
  const { analysis } = result
  const tool = tools.find(item => item.kind === analysis.kind)
  return <>
    <Link className="back-link" to={state?.demo ? '/demo' : '/analyze/' + analysis.kind}><ArrowLeft size={15} />Back to {state?.demo ? 'demo lab' : tool?.label.toLowerCase() ?? 'analysis'}</Link>
    <Heading kicker="ANALYSIS REPORT" title="Analysis results" description={(tool?.label ?? humanize(analysis.kind)) + ' · ' + dateTime(analysis.created_at)} action={<Button variant="outline" onClick={() => downloadReport(analysis)}><Download size={16} />Export redacted JSON</Button>} />
    {analysis.fact ? <Card className="risk-card">
      <span className="tool-icon rose"><FileSearch size={25} /></span><div><p className="kicker">EVIDENCE ASSESSMENT</p><h2>{factLabel(analysis.fact.state)}</h2><p>Assessment based on the evidence available for this submission.</p></div>
    </Card> : <Card className="risk-card">
      <span className="tool-icon purple"><ShieldCheck size={25} /></span><div><p className="kicker">OVERALL ASSESSMENT</p><h2>{analysis.risk.score == null ? 'Score unavailable' : percent(analysis.risk.score, 1)}</h2><p>{humanize(analysis.risk.method)} · {analysis.risk.uncertainty}</p></div><Status tone={tone(analysis.risk.level)}>{analysis.risk.level === 'review' ? 'Needs review' : humanize(analysis.risk.level)}</Status>
    </Card>}
    {analysis.risk.thresholds && analysis.risk.score !== null && <p className="empty-copy">
      Review threshold {percent(analysis.risk.thresholds.review)} · High threshold {percent(analysis.risk.thresholds.high)}
    </p>}
    {!!analysis.notices?.length && <Card className="result-card" role="status">
      <h3>Limited analysis</h3>
      <ul className="check-list">{analysis.notices.map(({ code, message }) => <li key={code}>{message}</li>)}</ul>
    </Card>}
    <div className="results-grid">
      <div className="result-column">
        {analysis.fact && <Evidence fact={analysis.fact} />}
        {analysis.ocr && <OCR data={analysis.ocr} image={result.image} />}
        {analysis.kind !== 'claim' && <Card className="result-card">
          <h2>Module assessments</h2><p>Scores and model versions for signals used in this report.</p>
          {analysis.modules.length ? <div className="module-list">{analysis.modules.map((module, index) => <article key={module.modality + index}>
            <div><h3>{humanize(module.modality)}{analysis.modules.filter(entry => entry.modality === module.modality).length > 1 && ' signal ' + analysis.modules.slice(0, index + 1).filter(entry => entry.modality === module.modality).length}</h3><p>{module.model ?? 'Model unavailable'}{module.version && ' · ' + module.version}</p></div>
            <div className="module-score"><b>{percent(module.probability, 1)}</b><Status tone={module.status === 'evaluated' ? 'success' : 'neutral'}>{humanize(module.status)}</Status></div>
            {module.benchmark_confidence && <details><summary>Held-out calibration</summary>
              <p>Across {module.benchmark_confidence.test_count.toLocaleString()} test examples, expected calibration error was {percent(module.benchmark_confidence.ece, 1)} and the Brier score was {module.benchmark_confidence.brier.toFixed(4)}.</p>
            </details>}
            {module.characteristics && <details><summary>URL characteristics</summary><dl className="value-grid">{Object.entries(module.characteristics).map(([key, value]) => <div key={key}><dt>{humanize(key)}</dt><dd>{Number(value.toFixed(3))}</dd></div>)}</dl></details>}
          </article>)}</div> : <p className="empty-copy">No module scores were returned.</p>}
        </Card>}
        {analysis.kind !== 'claim' && <Suspense fallback={<Skeleton />}>{analysis.modules.some(module => module.explanation.length) ? analysis.modules.map((module, index) => <Attribution key={module.modality + index} module={module} />) : <Card><Empty icon={AudioLines} title="No feature attributions available" description="Feature contributions appear when a compatible model returns an explanation." /></Card>}</Suspense>}
      </div>
      <aside className="result-column">
        {analysis.kind !== 'claim' && <Card className="result-card">
          <h3>Suspicious indicators</h3><p>Pattern matches that warrant review.</p>
          {analysis.indicators.length ? <ul className="indicator-list">{analysis.indicators.map(({ label, match, source }, index) => <li key={label + index}><b>{label}</b><mark>{match}</mark><small>{source === 'rule' ? 'Rule-based match' : humanize(source)}</small></li>)}</ul> : <p className="empty-copy">No rule-based indicators were returned.</p>}
        </Card>}
        <Card className="result-card"><h3>Recommended actions</h3><ul className="check-list">{analysis.precautions.map(item => <li key={item}>{item}</li>)}</ul></Card>
        <Card className="result-card"><h3>Analysis limitations</h3>{analysis.limitations.length ? <ul className="check-list">{analysis.limitations.map(item => <li key={item}>{item}</li>)}</ul> : <p className="empty-copy">The service supplied no additional limitations.</p>}</Card>
      </aside>
    </div>
  </>
}
