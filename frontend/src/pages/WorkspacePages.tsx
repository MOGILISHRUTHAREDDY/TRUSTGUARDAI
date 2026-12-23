import { ArrowRight, AudioLines, History, LockKeyhole, Moon, ShieldCheck, Sun, Trash2 } from 'lucide-react'
import { lazy, Suspense } from 'react'
import { Link } from 'react-router-dom'
import { Empty, Heading, Skeleton, Status, dateTime, humanize, percent } from '../components/common'
import { Button, Card } from '../components/ui/primitives'
import { tools } from '../navigation'
import { useWorkspace } from '../workspace'
import { factLabel, tone } from './Results'

const Attribution = lazy(() => import('../components/Attribution'))

export function HistoryPage() {
  const { history, historyEnabled, result, clear, forget } = useWorkspace()
  return <>
    <Heading kicker="WORKSPACE" title="Analysis history" description="Review analysis summaries saved on this device." action={history.length ? <Button variant="danger" onClick={clear}><Trash2 size={16} />Delete all</Button> : undefined} />
    {history.length ? <Card className="history-panel"><div className="table-scroll"><table className="data-table history-table"><thead><tr><th scope="col">Analysis</th><th scope="col">Date</th><th scope="col">Assessment</th><th scope="col">Risk score</th><th scope="col">Actions</th></tr></thead>
      <tbody>{history.map(item => <tr key={item.id}><th scope="row">{item.id === result?.analysis.id ? <Link className="inline-link" to={'/results/' + encodeURIComponent(item.id)}>{tools.find(tool => tool.kind === item.kind)?.label ?? humanize(item.kind)}</Link> : tools.find(tool => tool.kind === item.kind)?.label ?? humanize(item.kind)}</th><td>{dateTime(item.created_at)}</td><td><Status tone={tone(item.state ?? item.level)}>{item.state ? factLabel(item.state) : humanize(item.level)}</Status></td><td>{percent(item.score, 1)}</td><td><Button className="icon-button" variant="ghost" aria-label={'Delete ' + humanize(item.kind) + ' analysis from ' + dateTime(item.created_at)} onClick={() => forget(item.id)}><Trash2 size={16} /></Button></td></tr>)}</tbody></table></div></Card> :
      <Card><Empty icon={historyEnabled ? History : LockKeyhole} title={historyEnabled ? 'No saved analyses yet' : 'History is off'} description={historyEnabled ? 'New analyses will appear here as privacy-conscious summaries.' : 'Turn on local history in Settings to save analysis summaries in this browser.'} action={<Button asChild variant="outline"><Link to={historyEnabled ? '/analyze/text' : '/settings'}>{historyEnabled ? 'Start an analysis' : 'Go to privacy settings'}<ArrowRight size={15} /></Link></Button>} /></Card>}
  </>
}

export function Settings() {
  const { history, historyEnabled, setHistoryEnabled, clear, theme, setTheme } = useWorkspace()
  return <>
    <Heading kicker="PREFERENCES" title="Settings & privacy" description="Manage your appearance and the data stored on this device." />
    <Card className="settings-panel">
      <div className="list-heading"><span className="tool-icon purple"><Sun size={20} /></span><div><h2>Appearance</h2><p>Choose the theme for this browser.</p></div></div>
      <div className="theme-options" aria-label="Appearance options">{(['light', 'dark'] as const).map(mode => <Button key={mode} variant="outline" aria-pressed={theme === mode} onClick={() => setTheme(mode)}>{mode === 'dark' ? <Moon size={17} /> : <Sun size={17} />}{humanize(mode)}</Button>)}</div>
    </Card>
    <Card className="settings-panel">
      <div className="list-heading"><span className="tool-icon teal"><LockKeyhole size={20} /></span><div><h2>Local history</h2><p>History is optional and stays in this browser.</p></div></div>
      <div className="settings-row"><div><h3 id="history-label">Save analysis summaries</h3><p id="history-description">Keep dates, analysis types, and outcomes. Turning this off clears saved summaries.</p></div><input className="toggle" type="checkbox" role="switch" aria-labelledby="history-label" aria-describedby="history-description" checked={historyEnabled} onChange={event => setHistoryEnabled(event.target.checked)} /></div>
      <div className="settings-row"><div><h3>Delete saved data</h3><p>{history.length ? history.length + ' saved analyses in this browser.' : 'No analysis summaries are stored.'}</p></div><Button variant="danger" onClick={clear} disabled={!history.length}><Trash2 size={16} />Delete history</Button></div>
    </Card>
    <Card className="result-card"><h3>Submission and export</h3><p>Inputs are sent to the analysis service for processing. Detailed results and screenshots are held in this browser tab for the current session. Redacted JSON exports leave out submitted content, feature terms, source excerpts, and image data.</p></Card>
  </>
}

export function Explainability() {
  const { result } = useWorkspace()
  const attributions = result?.analysis.modules.filter(module => module.explanation.length) ?? []
  return <>
    <Heading kicker="MODEL INSIGHTS" title="Explainable AI" description="See the feature contributions associated with individual model predictions." />
    {attributions.length ? <div className="result-column"><Suspense fallback={<Skeleton />}>{attributions.map((module, index) => <Attribution key={module.modality + index} module={module} />)}</Suspense></div> :
      <Card><Empty icon={AudioLines} title="No analysis explanations yet" description="Run a text or URL analysis to see the explanation reported by a compatible model." action={<Button asChild><Link to="/analyze/text">Analyze a message</Link></Button>} /></Card>}
    <section className="section-block overview-grid">
      <Card className="result-card"><h3>Text attribution</h3><p>For a linear text model, TF-IDF values multiplied by model coefficients give each term’s contribution to raw log-odds.</p></Card>
      <Card className="result-card"><h3>URL attribution</h3><p>Interventional linear SHAP relates URL feature values to the training reference. Each contribution indicates how that feature affected the model’s raw log-odds.</p></Card>
      <Card className="result-card"><h3>Rule-based indicators</h3><p>Pattern matches identify phrases and URL characteristics that deserve inspection. They are listed independently of learned attributions.</p></Card>
      <Card className="result-card"><h3>Interpreting explanations</h3><p>Attributions describe a model’s behavior on the current input. Independent verification is needed before drawing conclusions about fraud or intent.</p></Card>
    </section>
  </>
}

export function About() {
  const methods = [
    ['Text and email', 'Calibrated classifiers estimate spam probability on English SMS and historical email benchmarks. Email falls back to the SMS model if the email artifact is absent. Phrase rules flag recognizable requests.'],
    ['URL structure', 'Static features describe the URL itself, including hostname shape, encoding, special characters, and look-alike patterns. Submitted links are analyzed without fetching their content.'],
    ['Screenshot processing', 'Image preprocessing and OCR extract text and locate suspicious regions. QR payloads can contribute URL signals without navigating to their destinations. Low OCR confidence can leave a text signal unavailable.'],
    ['Risk aggregation', 'A single usable model contributes its calibrated benchmark estimate. With several usable model signals, the maximum is used as a heuristic. Strongly disagreeing signals are marked for review.'],
    ['Claim verification', 'The fact-check workspace compares submitted statements with available source material and reports evidence states. Source coverage, recency, language, and ambiguity can limit the outcome.'],
    ['Evaluation and explanations', 'Results use held-out evaluation artifacts for each benchmark. Grouped splits help mitigate leakage, and calibration uses its own partition. Feature contributions describe the model score for a specific input.'],
  ]
  return <>
    <Heading kicker="PREFERENCES" title="About & methodology" description="How TruthLens AI processes input, evaluates models, and communicates uncertainty." />
    <Card className="result-card about-intro"><span className="tool-icon purple"><ShieldCheck size={24} /></span><div><h2>Decision support for suspicious content</h2><p>Use model estimates, pattern matches, and source evidence to decide what to verify next. Review the original context before taking action or sharing a claim.</p></div></Card>
    <section className="section-block overview-grid">{methods.map(([title, description]) => <Card className="result-card" key={title}><h3>{title}</h3><p>{description}</p></Card>)}</section>
  </>
}

export function NotFound() {
  return <><Heading title="Page unavailable" /><Card><Empty title="We couldn’t find this page" description="Open the overview to choose an analysis or find a model dashboard." action={<Button asChild><Link to="/">Back to overview</Link></Button>} /></Card></>
}
