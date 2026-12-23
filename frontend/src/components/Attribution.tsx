import { Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import type { Module } from '../api'
import { humanize } from './common'
import { Card } from './ui/primitives'

export default function Attribution({ module }: { module: Module }) {
  const values = module.explanation.filter(item => Number.isFinite(item.contribution))
  if (values.length === 0) return null
  return <Card className="result-card">
    <h3>{humanize(module.modality)} feature attribution</h3>
    <p>{module.explanation_method ?? 'Model feature contributions'}{module.version && ' · ' + module.version}</p>
    <div className="chart" style={{ height: Math.max(200, values.length * 28 + 42) }} aria-hidden="true">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={values} layout="vertical" margin={{ left: 4, right: 22, top: 6, bottom: 4 }}>
          <CartesianGrid stroke="var(--border)" horizontal={false} />
          <XAxis type="number" stroke="var(--muted)" fontSize={11} />
          <YAxis type="category" dataKey="feature" width={115} stroke="var(--muted)" fontSize={11} tickFormatter={value => value.length > 17 ? value.slice(0, 16) + '…' : value} />
          <Tooltip contentStyle={{ background: 'var(--surface)', borderColor: 'var(--border)', color: 'var(--text)' }} cursor={{ fill: 'var(--surface-alt)' }} />
          <Bar dataKey="contribution" name="Contribution" barSize={13} isAnimationActive={false} radius={3}>
            {values.map((item, index) => <Cell key={item.feature + index} fill={item.contribution >= 0 ? 'var(--primary)' : 'var(--chart-teal)'} />)}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
    <div className="legend"><span><i className="positive-dot" />Increases model score</span><span><i className="negative-dot" />Decreases model score</span></div>
    <details><summary>Feature contribution values</summary><dl className="value-grid">
      {module.explanation_baseline != null && <div><dt>Baseline log-odds</dt><dd>{module.explanation_baseline.toFixed(4)}</dd></div>}
      {module.explanation_remainder != null && <div><dt>Remaining contributions</dt><dd>{module.explanation_remainder.toFixed(4)}</dd></div>}
      {module.explanation_margin != null && <div><dt>Raw log-odds</dt><dd>{module.explanation_margin.toFixed(4)}</dd></div>}
      {values.map((item, index) => <div key={item.feature + index}><dt>{item.feature}</dt><dd>{item.contribution.toFixed(4)}</dd></div>)}</dl></details>
  </Card>
}
