import { useQuery } from '@tanstack/react-query'
import { ChartNoAxesCombined, Database, Layers3, Mail } from 'lucide-react'
import { useState } from 'react'
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Link } from 'react-router-dom'
import { evaluations, readiness, type Evaluation, type Manifest } from '../api'
import { Empty, ErrorNotice, Heading, Skeleton, Status, humanize, percent } from '../components/common'
import { Button, Card } from '../components/ui/primitives'
import study from '../evaluation-study.json'

const benchLabels = { sms: 'SMS spam benchmark', email: 'Email spam benchmark', urls: 'URL reputation benchmark' }
const metrics = [
  ['accuracy', 'Accuracy'], ['precision', 'Precision'], ['recall', 'Recall'], ['f1', 'F1 score'],
  ['roc_auc', 'ROC-AUC'], ['pr_auc', 'Average precision'], ['fpr', 'False positive rate'], ['fnr', 'False negative rate'],
  ['ece', 'Calibration error'], ['brier', 'Brier score'], ['latency_ms_p50', 'Median latency'],
  ['latency_ms_p95', '95th-percentile latency'], ['train_seconds', 'Training duration'],
] as const

function metricValue(value: number | null | undefined, unit?: string) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—'
  if (unit?.startsWith('latency')) return value.toFixed(3) + ' ms'
  if (unit === 'train_seconds') return value.toFixed(2) + ' s'
  if (unit === 'brier') return value.toFixed(4)
  return percent(value, 1)
}

const tooltipStyle = { background: 'var(--surface)', borderColor: 'var(--border)', color: 'var(--text)' }
const chartColors = ['var(--primary)', 'var(--chart-teal)', 'var(--chart-amber)']
const shortModelNames: Record<string, string> = { 'Logistic Regression': 'Logistic', 'Random Forest': 'Forest' }

type Study = (typeof study.sms.study)['DistilBERT']

function OperatingPoints({ entry }: { entry: Study }) {
  const [index, setIndex] = useState(3)
  const point = entry.thresholds[index]
  if (!point) return null
  const f1 = entry.intervals.f1
  return <Card className="result-card">
    <h3>Precision–recall and threshold trade-offs</h3>
    <p>Held-out F1 95% interval {f1.map(value => percent(value, 1)).join('–')} at threshold 0.50. Bootstrap resamples {entry.groups.toLocaleString()} groups.</p>
    <div className="chart" aria-hidden="true"><ResponsiveContainer width="100%" height="100%">
      <LineChart data={entry.curve}><CartesianGrid stroke="var(--border)" />
        <XAxis dataKey="recall" type="number" domain={[0, 1]} tickFormatter={value => percent(value)} />
        <YAxis domain={[0, 1]} width={45} tickFormatter={value => percent(value)} />
        <Tooltip contentStyle={tooltipStyle} formatter={value => typeof value === 'number' ? percent(value, 1) : value} />
        <Line dataKey="precision" stroke="var(--primary)" dot={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer></div>
    <label className="select-label">Benchmark classification threshold
      <select value={index} onChange={event => setIndex(Number(event.target.value))}>
        {entry.thresholds.map(({ threshold }, position) => <option key={threshold} value={position}>{threshold.toFixed(2)}</option>)}
      </select>
    </label>
    <dl className="value-grid"><div><dt>Precision</dt><dd>{percent(point.precision, 1)}</dd></div>
      <div><dt>Recall</dt><dd>{percent(point.recall, 1)}</dd></div>
      <div><dt>False positives</dt><dd>{point.fp}</dd></div>
      <div><dt>False negatives</dt><dd>{point.fn}</dd></div></dl>
  </Card>
}

function ModelDetails({ model, labels, entry }: { model: Evaluation; labels: [string, string]; entry?: Study }) {
  const matrix = model.confusion_matrix
  const calibration = [{ predicted: 0, ideal: 0 }, ...(model.calibration ?? []), { predicted: 1, ideal: 1 }].map(point => ({ ...point, ideal: point.predicted }))
  const hasCalibration = (model.calibration?.length ?? 0) > 0
  return <div className="overview-grid model-details">
    <Card className="result-card">
      <h3>Confusion matrix</h3><p>Held-out counts by predicted and actual class.</p>
      <div className="table-scroll"><table className="data-table matrix"><thead><tr><th scope="col">Actual / predicted</th>{labels.map(label => <th scope="col" key={label}>{label}</th>)}</tr></thead><tbody>{labels.map((label, row) => <tr key={label}><th scope="row">{label}</th>{labels.map((_, column) => <td key={column} className={row === column ? 'matrix-correct' : 'matrix-error'}>{matrix?.[row]?.[column]?.toLocaleString() ?? '—'}</td>)}</tr>)}</tbody></table></div>
      <h3 className="table-heading">Per-class performance</h3>
      <div className="table-scroll"><table className="data-table"><thead><tr><th scope="col">Class</th><th scope="col">Precision</th><th scope="col">Recall</th><th scope="col">F1</th><th scope="col">Support</th></tr></thead>
        <tbody>{labels.map((label, index) => {
          const row = model.per_class?.[String(index)]
          return <tr key={label}><th scope="row">{label}</th><td>{percent(row?.precision, 1)}</td><td>{percent(row?.recall, 1)}</td><td>{percent(row?.['f1-score'], 1)}</td><td>{row?.support?.toLocaleString() ?? '—'}</td></tr>
        })}</tbody></table></div>
    </Card>
    <Card className="result-card">
      <h3>Reliability curve</h3><p>Observed positive rate against predicted probability.</p>
      {hasCalibration ? <>
        <div className="chart" aria-hidden="true"><ResponsiveContainer width="100%" height="100%">
          <LineChart data={calibration} margin={{ left: 0, right: 16, top: 6, bottom: 5 }}>
            <CartesianGrid stroke="var(--border)" /><XAxis dataKey="predicted" type="number" domain={[0, 1]} stroke="var(--muted)" fontSize={11} tickFormatter={value => percent(value)} /><YAxis width={45} domain={[0, 1]} stroke="var(--muted)" fontSize={11} tickFormatter={value => percent(value)} /><Tooltip contentStyle={tooltipStyle} formatter={value => typeof value === 'number' ? percent(value, 1) : value} />
            <Legend /><Line type="linear" dataKey="ideal" name="Ideal" stroke="var(--muted)" strokeDasharray="4 4" dot={false} isAnimationActive={false} />
            <Line type="linear" dataKey="observed" name="Observed" stroke="var(--primary)" strokeWidth={2} connectNulls isAnimationActive={false} />
          </LineChart>
        </ResponsiveContainer></div>
        <details><summary>Calibration values</summary><dl className="value-grid">{model.calibration.map((point, index) => <div key={index}><dt>Predicted {percent(point.predicted, 1)}</dt><dd>Observed {percent(point.observed, 1)}</dd></div>)}</dl></details>
      </> : <p className="empty-copy">No calibration points were recorded.</p>}
    </Card>
    {entry && <OperatingPoints key={model.name} entry={entry} />}
    <Card className="result-card error-analysis"><h3>Error analysis</h3><p>Representative errors identify held-out row numbers without exposing source text or URLs.</p>
      {Array.isArray(model.errors) && model.errors.length ?
        <div className="table-scroll"><table className="data-table"><thead><tr><th scope="col">Error type</th><th scope="col">Held-out row</th><th scope="col">Positive-class probability</th></tr></thead>
          <tbody>{model.errors.map((item, index) => <tr key={index}><th scope="row">{humanize(item.case)}</th><td>{item.test_row}</td><td>{percent(item.probability, 2)}</td></tr>)}</tbody>
        </table></div> : <p className="empty-copy">No representative errors were recorded in the artifact.</p>}
      <p className="empty-copy">These errors describe the held-out benchmark. New data, adversarial phrasing, and shifts in prevalence can change performance.</p>
    </Card>
  </div>
}

function Benchmark({ manifest, benchmark }: { manifest: Manifest; benchmark: keyof typeof benchLabels }) {
  const [current, setCurrent] = useState(manifest.models[0]?.name ?? '')
  const active = manifest.models.find(model => model.name === current)
  const cohort = study[benchmark]
  const candidate = (cohort.study as Record<string, Study>)[current]
  const entry = cohort.version === manifest.version && cohort.split_sha256 === manifest.split_sha256
    && candidate?.version === (active?.version ?? manifest.version) ? candidate : undefined
  const modelNames = ['Logistic Regression', 'Random Forest', ...(benchmark === 'email' ? [] : ['XGBoost']), ...(benchmark === 'sms' ? ['DistilBERT'] : [])]
  const absent = modelNames.filter(name => !manifest.models.some(model => model.name.toLowerCase() === name.toLowerCase()))
  return <>
    <div className="metric-grid">
      <Card><span>Dataset size</span><b>{manifest.size.toLocaleString()}</b></Card>
      <Card><span>Held-out examples</span><b>{(typeof manifest.split?.test === 'number' ? manifest.split.test : manifest.split?.test?.count)?.toLocaleString() ?? '—'}</b></Card>
      <Card><span>Evaluated models</span><b>{manifest.models.length}</b></Card>
    </div>
    <Card className="result-card">
      <h2>Model comparison</h2><p>Held-out scores from a shared evaluation protocol.</p>
      {!!manifest.models.length && <div className="chart" aria-hidden="true"><ResponsiveContainer width="100%" height="100%"><BarChart data={manifest.models} margin={{ right: 12, left: 0, top: 10 }}><CartesianGrid stroke="var(--border)" vertical={false} /><XAxis dataKey="name" stroke="var(--muted)" fontSize={11} interval={0} tickFormatter={(name: string) => shortModelNames[name] ?? name} /><YAxis width={45} domain={[0, 1]} stroke="var(--muted)" fontSize={11} tickFormatter={value => percent(value)} /><Tooltip contentStyle={tooltipStyle} formatter={value => typeof value === 'number' ? percent(value, 1) : value} /><Legend />{(['precision', 'recall', 'f1'] as const).map((key, index) => <Bar dataKey={key} name={key === 'f1' ? 'F1 score' : humanize(key)} fill={chartColors[index]} key={key} radius={[4, 4, 0, 0]} isAnimationActive={false} />)}</BarChart></ResponsiveContainer></div>}
      <div className="table-scroll"><table className="data-table comparison-table">
        <thead><tr><th scope="col">Metric</th>{manifest.models.map(model => <th scope="col" key={model.name}>{model.name}</th>)}</tr></thead>
        <tbody>{metrics.map(([key, label]) => <tr key={key}><th scope="row">{label}</th>{manifest.models.map(model => <td key={model.name}>{metricValue(model[key], key)}</td>)}</tr>)}</tbody>
      </table></div>
      {!!absent.length && <div className="not-evaluated">{absent.map(name => <span key={name}>{name} <Status>Not evaluated</Status></span>)}</div>}
    </Card>
    {active && <section className="section-block">
      <div className="section-title"><div><h2>Detailed evaluation</h2><p>Review the model’s reliability, class performance, and errors.</p></div><label className="select-label">Model<select value={current} onChange={event => setCurrent(event.target.value)}>{manifest.models.map(model => <option key={model.name}>{model.name}</option>)}</select></label></div>
      <ModelDetails model={active} labels={benchmark === 'urls' ? ['Benign', 'Malicious'] : ['Ham', 'Spam']} entry={entry} />
    </section>}
  </>
}

export function Models() {
  const [benchmark, setBenchmark] = useState<keyof typeof benchLabels>('sms')
  const query = useQuery({ queryKey: ['evaluations'], queryFn: evaluations, retry: false, staleTime: 60_000 })
  const manifest = query.data?.benchmarks?.[benchmark]
  return <>
    <Heading kicker="MODEL INSIGHTS" title="Model performance" description="Explore measured scores, calibration, latency, and errors from evaluation artifacts." />
    <div className="tab-list" aria-label="Benchmark selection">{Object.entries(benchLabels).map(([key, name]) => <button type="button" className={benchmark === key ? 'tab-active' : undefined} aria-pressed={benchmark === key} key={key} onClick={() => setBenchmark(key as keyof typeof benchLabels)}>{name}</button>)}</div>
    {query.isPending ? <Card><Skeleton /></Card> : query.isError ? <Card className="result-card"><ErrorNotice message={query.error.message} /><Button variant="outline" onClick={() => void query.refetch()}>Retry</Button></Card> : manifest && manifest.models.length ? <Benchmark key={benchmark + manifest.version} manifest={manifest} benchmark={benchmark} /> : <Card><Empty icon={ChartNoAxesCombined} title="Not evaluated" description="No evaluation artifact was found for this benchmark. Results will appear after a model is trained and evaluated." action={<Button asChild variant="outline"><Link to="/datasets">View datasets and models</Link></Button>} /></Card>}
  </>
}

export function Datasets() {
  const query = useQuery({ queryKey: ['evaluations'], queryFn: evaluations, retry: false, staleTime: 60_000 })
  const serving = useQuery({ queryKey: ['readiness'], queryFn: readiness, retry: false, staleTime: 30_000 })
  return <>
    <Heading kicker="MODEL INSIGHTS" title="Datasets & models" description="Review benchmark scope, artifact provenance, and serving status." />
    <div className="dataset-grid">
      <Card className="result-card"><div className="list-heading"><span className="tool-icon purple"><Database size={19} /></span><h2>SMS Spam Collection</h2></div><p>English SMS labeled ham or spam. Similar message templates stay in the same partition. TF-IDF is fitted on training data.</p><a className="inline-link" href="https://archive.ics.uci.edu/dataset/228/sms+spam+collection" target="_blank" rel="noopener noreferrer">Dataset publisher</a></Card>
      <Card className="result-card"><div className="list-heading"><span className="tool-icon blue"><Mail size={19} /></span><h2>SpamAssassin Public Corpus</h2></div><p>Historical email labeled ham or spam. The benchmark uses the subject and inline message text. Modern phishing remains unmeasured.</p><a className="inline-link" href="https://spamassassin.apache.org/old/publiccorpus/readme.html" target="_blank" rel="noopener noreferrer">Dataset publisher</a></Card>
      <Card className="result-card"><div className="list-heading"><span className="tool-icon teal"><Layers3 size={19} /></span><h2>PhiUSIIL Phishing URL Dataset</h2></div><p>Static URL features support classification. Domain grouping keeps related hostnames in the same split, and benchmark labels reflect their source collection.</p><a className="inline-link" href="https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset" target="_blank" rel="noopener noreferrer">Dataset publisher</a></Card>
    </div>
    <section className="section-block"><div className="section-title"><div><h2>Active artifacts</h2><p>Metadata reported by the backend model registry.</p></div></div>
      {query.isPending ? <Card><Skeleton /></Card> : query.isError ? <Card className="result-card"><ErrorNotice message={query.error.message} /><Button variant="outline" onClick={() => void query.refetch()}>Retry</Button></Card> : <div className="overview-grid">{(Object.keys(benchLabels) as (keyof typeof benchLabels)[]).map(key => {
        const artifact = query.data?.benchmarks?.[key]
        const version = serving.data?.models?.[key]
        const available = serving.data?.available?.[key]
        return <Card className="result-card" key={key}><div className="list-heading"><h3>{benchLabels[key]}</h3><Status tone={version ? 'success' : 'neutral'}>{version ? 'Serving' : serving.isPending ? 'Checking status' : 'Serving unavailable'}</Status></div>
          {available?.length ? <p>Loaded models: {available.join(", ")}</p> : null}
          {artifact ? <dl className="value-grid artifact-values"><div><dt>Version</dt><dd>{artifact.version}</dd></div><div><dt>Protocol</dt><dd>{artifact.protocol}</dd></div><div><dt>Dataset SHA-256</dt><dd>{artifact.dataset_sha256}</dd></div>{Object.entries(artifact.split ?? {}).map(([name, part]) => <div key={name}><dt>{humanize(name)}</dt><dd>{(typeof part === 'number' ? part : part.count).toLocaleString()} examples</dd></div>)}</dl> : <p className="empty-copy">Not evaluated. No artifact was reported for this benchmark.</p>}</Card>
      })}</div>}
    </section>
  </>
}
