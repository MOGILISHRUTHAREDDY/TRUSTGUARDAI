import { lazy, Suspense, useEffect } from 'react'
import { Outlet, Route, Routes, useLocation } from 'react-router-dom'
import { Shell } from './components/Shell'
import { tools } from './navigation'
import { AnalysisForm } from './pages/AnalysisForm'
import { Skeleton } from './components/common'
import { Landing, Overview } from './pages/Overview'
import { Results } from './pages/Results'
import { About, Explainability, HistoryPage, NotFound, Settings } from './pages/WorkspacePages'
import { WorkspaceProvider } from './workspace'

const Models = lazy(() => import('./pages/Models').then(page => ({ default: page.Models })))
const Datasets = lazy(() => import('./pages/Models').then(page => ({ default: page.Datasets })))
const Demo = lazy(() => import('./pages/Demo'))

function WorkspaceLayout() {
  return <Shell><Suspense fallback={<Skeleton />}><Outlet /></Suspense></Shell>
}

function PageFocus() {
  const { pathname } = useLocation()
  useEffect(() => {
    document.querySelector<HTMLElement>('main')?.focus({ preventScroll: true })
    window.scrollTo(0, 0)
  }, [pathname])
  return null
}

export function App() {
  return <WorkspaceProvider>
    <PageFocus />
    <Routes>
      <Route path="/welcome" element={<Landing />} />
      <Route element={<WorkspaceLayout />}>
        <Route index element={<Overview />} />
        <Route path="demo" element={<Demo />} />
        {tools.map(tool => <Route key={tool.kind} path={'analyze/' + tool.kind} element={<AnalysisForm key={tool.kind} kind={tool.kind} />} />)}
        <Route path="results/:id?" element={<Results />} />
        <Route path="history" element={<HistoryPage />} />
        <Route path="models" element={<Models />} />
        <Route path="explainability" element={<Explainability />} />
        <Route path="datasets" element={<Datasets />} />
        <Route path="settings" element={<Settings />} />
        <Route path="about" element={<About />} />
        <Route path="*" element={<NotFound />} />
      </Route>
    </Routes>
  </WorkspaceProvider>
}
