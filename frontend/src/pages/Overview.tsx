import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowDownRight, ArrowRight, ArrowUpRight, ChevronRight, CircleHelp, History, LockKeyhole, ScanLine, ShieldCheck, Sparkles } from 'lucide-react'
import { Link } from 'react-router-dom'
import { readiness } from '../api'
import { Brand, Empty, Heading, Skeleton, Status, dateTime, humanize } from '../components/common'
import { Button, Card } from '../components/ui/primitives'
import { tools } from '../navigation'
import { useWorkspace } from '../workspace'

function ToolCards() {
  return <div className="tool-grid">
    {tools.map(({ kind, label, icon: Icon, color, description }) => <Link className="tool-card" to={'/analyze/' + kind} key={kind}>
      <div className="tool-card-top"><span className={'tool-icon ' + color}><Icon size={21} strokeWidth={1.8} /></span><ArrowUpRight className="tool-arrow" size={18} aria-hidden="true" /></div>
      <h3>{label}</h3><p>{description}</p>
    </Link>)}
    <Link className="tool-card guide-card" to="/about"><div className="tool-card-top"><span className="tool-icon slate"><CircleHelp size={21} strokeWidth={1.8} /></span><ArrowUpRight className="tool-arrow" size={18} aria-hidden="true" /></div><h3>How it works</h3><p>Learn how scores, evidence, and model explanations are produced.</p></Link>
  </div>
}

function Hero({ landing = false }: { landing?: boolean }) {
  return <section className={'hero' + (landing ? ' landing-hero' : '')}>
    <div className="hero-copy">
      <div className="hero-label"><span><ScanLine size={14} /></span> THREAT ANALYSIS WORKSPACE</div>
      {landing ? <h1>Investigate the suspicious.<br /><em>See what stands out.</em></h1> : <h2>Investigate the suspicious.<br /><em>See what stands out.</em></h2>}
      <p>Analyze messages, links, screenshots, and claims with machine learning and transparent evidence.</p>
      <div className="hero-actions"><Button asChild><Link to={landing ? '/' : '/analyze/text'}>{landing ? 'Open workspace' : 'Start an analysis'}<ArrowRight size={16} /></Link></Button>{landing && <Button asChild variant="ghost"><Link to="/about">Read the methodology</Link></Button>}</div>
    </div>
    <div className="hero-art" aria-hidden="true">
      <div className="orbit orbit-outer" /><div className="orbit orbit-middle" /><div className="orbit orbit-inner" />
      <span className="orbit-node node-one" /><span className="orbit-node node-two" /><span className="orbit-node node-three" />
      <div className="art-plate"><ShieldCheck strokeWidth={1.35} /></div>
      <span className="art-corner top-left" /><span className="art-corner top-right" /><span className="art-corner bottom-left" /><span className="art-corner bottom-right" />
    </div>
  </section>
}

function ReadinessPanel() {
  const query = useQuery({ queryKey: ['readiness'], queryFn: readiness, retry: false, staleTime: 30_000 })
  const services = [
    { label: 'Text classifier', version: query.data?.models?.sms, ready: !!query.data?.models?.sms },
    { label: 'Email classifier', version: query.data?.models?.email, ready: !!query.data?.models?.email },
    { label: 'URL classifier', version: query.data?.models?.urls, ready: !!query.data?.models?.urls },
    { label: 'Screenshot OCR', version: null, ready: query.data?.ocr === true },
  ]
  const missing = Object.entries(query.data?.missing_models ?? {}).flatMap(([dataset, models]) =>
    models.map(model => dataset + ' ' + model))
  return <Card className="overview-panel">
    <div className="list-heading"><span className="tool-icon teal"><Activity size={19} /></span><div><h3>System readiness</h3><p>Live analysis service status</p></div></div>
    {query.isPending ? <Skeleton /> : query.isError ? <div className="status-error"><Status>Service unavailable</Status><Button variant="ghost" onClick={() => void query.refetch()}>Retry</Button></div> :
      <>
        {query.data.status === 'degraded' && <div role="status">
          <p>Reduced service in the {query.data.profile} profile.</p>
          {missing.length > 0 && <p>Required models unavailable: {missing.join(', ')}.</p>}
          {query.data.email_mode === 'sms_fallback' && <p>Email analysis uses the SMS spam model.</p>}
          {query.data.email_mode === 'rules_only' && <p>Email analysis can still check indicators and links.</p>}
        </div>}
        <ul className="service-list">{services.map(({ label, version, ready }) => <li key={label}><span>{label}{version && <small>{version}</small>}</span><Status tone={ready ? 'success' : 'neutral'}>{ready ? 'Ready' : label === 'Screenshot OCR' && query.data?.ocr_status === 'checking' ? 'Checking' : 'Unavailable'}</Status></li>)}</ul>
      </>}
  </Card>
}

export function Overview() {
  const { historyEnabled, history } = useWorkspace()
  return <>
    <Heading kicker="WORKSPACE" title="Overview" description="Inspect suspicious content and review the signals behind each assessment." action={<Button asChild variant="outline"><Link to="/history"><History size={16} />View history</Link></Button>} />
    <Hero />
    <section className="section-block">
      <div className="section-title"><div><h2>Analysis tools</h2><p>Choose what you want to investigate.</p></div><ArrowDownRight size={19} aria-hidden="true" /></div>
      <ToolCards />
    </section>
    <div className="overview-grid">
      <Card className="overview-panel">
        <div className="list-heading"><span className="tool-icon purple"><History size={19} /></span><div><h3>Recent activity</h3><p>Saved to this browser</p></div><Link className="inline-link" to="/history">View all <ChevronRight size={14} /></Link></div>
        {history.length ? <ul className="service-list">{history.slice(0, 3).map(item => <li key={item.id}><span>{tools.find(tool => tool.kind === item.kind)?.label ?? humanize(item.kind)}<small>{dateTime(item.created_at)}</small></span><Status>{humanize(item.state ?? item.level)}</Status></li>)}</ul> :
          <Empty icon={historyEnabled ? History : LockKeyhole} title={historyEnabled ? 'No saved analyses yet' : 'History is off'} description={historyEnabled ? 'Your next analysis will appear here.' : 'Enable local history to keep a record of your results.'} />}
      </Card>
      <ReadinessPanel />
    </div>
  </>
}

export function Landing() {
  return <div className="landing-page">
    <header className="landing-nav"><Link to="/welcome"><Brand /></Link><Button asChild variant="outline"><Link to="/">Open workspace <ArrowUpRight size={16} /></Link></Button></header>
    <main><Hero landing /><section className="section-block"><div className="section-title"><div><h2>Explore the workspace</h2><p>Five tools for inspecting suspicious content.</p></div><Sparkles size={22} /></div><ToolCards /></section></main>
    <footer className="workspace-footer"><span>TruthLens AI</span><Link to="/about">Methodology and limitations</Link></footer>
  </div>
}
