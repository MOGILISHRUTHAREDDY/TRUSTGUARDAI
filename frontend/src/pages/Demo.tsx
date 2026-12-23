import { useMutation } from '@tanstack/react-query'
import { ArrowRight, LoaderCircle } from 'lucide-react'
import { useNavigate } from 'react-router-dom'
import { submit } from '../api'
import { ErrorNotice, Heading } from '../components/common'
import { Button, Card } from '../components/ui/primitives'
import { tools, type AnalysisKind } from '../navigation'
import { useWorkspace } from '../workspace'

type Example = { title: string; kind: AnalysisKind; value: string }

const examples: Example[] = [
  { title: 'An ordinary text message', kind: 'text', value: 'Can we meet for coffee at 4? I can bring the notebook.' },
  { title: 'A job offer with an upfront fee', kind: 'text', value: 'Work from home. Your application is approved. Pay a registration fee to secure your remote position.' },
  { title: 'An email asking for credentials', kind: 'email', value: 'Subject: Account review\n\nSend your password immediately to verify your account.' },
  { title: 'A reserved example URL', kind: 'url', value: 'https://example.com/help' },
  { title: 'A suspicious-looking URL', kind: 'url', value: 'https://account-review.example/confirm/login?session=example' },
  { title: 'A suspicious advertisement', kind: 'screenshot', value: '/demo-assets/prize.png' },
  { title: 'A suspicious job offer screenshot', kind: 'screenshot', value: '/demo-assets/job.png' },
  { title: 'A QR payment request', kind: 'screenshot', value: '/demo-assets/qr.png' },
  { title: 'A claim covered by the evidence index', kind: 'claim', value: 'Apollo 11 landed on the Moon in 1969.' },
  { title: 'A claim outside the evidence index', kind: 'claim', value: 'The city opened two new libraries last month.' },
]

export default function Demo() {
  const { save } = useWorkspace()
  const navigate = useNavigate()
  const run = useMutation({
    gcTime: 0,
    async mutationFn(example: Example) {
      let payload: string | File = example.value
      if (example.kind === 'screenshot') {
        const response = await fetch(example.value)
        if (!response.ok || !response.headers.get('content-type')?.startsWith('image/png')) {
          throw new Error('The sample screenshot is unavailable.')
        }
        payload = new File([await response.blob()], example.value.split('/').at(-1) ?? 'sample.png', { type: 'image/png' })
      }
      return { analysis: await submit(example.kind, payload), image: typeof payload === 'string' ? undefined : payload }
    },
    onSuccess(entry) {
      save(entry, false)
      navigate('/results/' + encodeURIComponent(entry.analysis.id), { state: { demo: true } })
    },
  })
  return <>
    <Heading title="Demo lab" description="Run a synthetic example through the live analyzer. Demo runs stay out of browser history." />
    {run.isError && <ErrorNotice message={run.error.message} />}
    <div className="dataset-grid">
      {examples.map(example => <Card className="result-card demo-example" key={example.title}>
        <span className="kicker">{tools.find(tool => tool.kind === example.kind)?.label}</span>
        <h2>{example.title}</h2>
        {example.kind === 'screenshot' ? <img src={example.value} alt={example.title} loading="lazy" width={780} height={570} /> : <p>{example.value}</p>}
        <Button variant="outline" disabled={run.isPending} onClick={() => run.mutate(example)}>
          {run.isPending && run.variables === example ? <>Analyzing <LoaderCircle size={16} className="spinner" /></> : <>Analyze sample <ArrowRight size={16} /></>}
        </Button>
      </Card>)}
    </div>
  </>
}
