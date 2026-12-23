import { AudioLines, ChartNoAxesCombined, Database, FlaskConical, History, Image, Info, LayoutGrid, Link2, Mail, MessageSquareText, ScanSearch, Settings } from 'lucide-react'

export type AnalysisKind = 'text' | 'email' | 'url' | 'screenshot' | 'claim'

export const tools = [
  { kind: 'text', label: 'Text analysis', title: 'Analyze a message', icon: MessageSquareText, color: 'purple', description: 'Check SMS, chat messages, and social posts for signs of a scam.', field: 'Message to analyze', example: 'Training example: Your parcel is on hold. Pay a re-delivery fee today at https://delivery.example/status. Share your one-time code to confirm.', placeholder: 'Paste a message, chat, or social media post…' },
  { kind: 'email', label: 'Email analysis', title: 'Analyze an email', icon: Mail, color: 'blue', description: 'Look for impersonation, unusual requests, and phishing signals in email.', field: 'Email content', example: 'Subject: Account review required\n\nTraining example: Verify your payment today at https://accounts.example/update to keep your account active.', placeholder: 'Paste the email subject and body…' },
  { kind: 'url', label: 'URL scanner', title: 'Scan a URL', icon: Link2, color: 'teal', description: 'Inspect a link’s structure for phishing signals without visiting it.', field: 'URL to scan', example: 'https://account-verify.example/secure/login?session=training', placeholder: 'https://example.com' },
  { kind: 'screenshot', label: 'Screenshot analysis', title: 'Analyze a screenshot', icon: Image, color: 'amber', description: 'Extract text and highlight suspicious regions in messages or ads.', field: 'Screenshot', example: '', placeholder: '' },
  { kind: 'claim', label: 'Fact-check workspace', title: 'Check a factual claim', icon: ScanSearch, color: 'rose', description: 'Compare factual claims and news excerpts with available evidence.', field: 'Claim or article excerpt', example: 'Apollo 11 landed on the Moon in 1969.', placeholder: 'Enter a factual claim or paste a short excerpt…' },
] satisfies { kind: AnalysisKind; label: string; title: string; icon: typeof Mail; color: string; description: string; field: string; example: string; placeholder: string }[]

export const navSections = [
  { title: 'Workspace', items: [{ path: '/', label: 'Overview', icon: LayoutGrid }, { path: '/demo', label: 'Demo lab', icon: FlaskConical }, { path: '/history', label: 'Analysis history', icon: History }] },
  { title: 'Analysis tools', items: tools.map(tool => ({ path: '/analyze/' + tool.kind, label: tool.label, icon: tool.icon })) },
  { title: 'Model insights', items: [{ path: '/models', label: 'Model performance', icon: ChartNoAxesCombined }, { path: '/explainability', label: 'Explainable AI', icon: AudioLines }, { path: '/datasets', label: 'Datasets & models', icon: Database }] },
  { title: 'Preferences', items: [{ path: '/settings', label: 'Settings & privacy', icon: Settings }, { path: '/about', label: 'About & methodology', icon: Info }] },
]
