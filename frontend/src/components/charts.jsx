import { Bar, BarChart, CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const BRAND = '#4f46e5'
const AXIS = { fontSize: 12, fill: '#64748b' }
const GRID = '#e2e8f0'
const shortDate = (d) => d.slice(5).replace('-', '/')

function Tip({ active, payload, label, format }) {
  if (!active || !payload?.length) return null
  return (
    <div className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs shadow">
      <div className="mb-1 font-medium text-slate-700">{label}</div>
      {payload.map((p) => (
        <div key={p.dataKey} className="text-slate-600">
          {p.name}：{format(p.value, p.payload)}
        </div>
      ))}
    </div>
  )
}

export function AttemptsChart({ data, height = 200 }) {
  const rows = data.map((d) => ({ ...d, day: shortDate(d.date) }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={rows} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={GRID} />
        <XAxis dataKey="day" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} />
        <YAxis allowDecimals={false} tick={AXIS} tickLine={false} axisLine={false} />
        <Tooltip cursor={{ fill: '#f1f5f9' }} content={<Tip format={(v) => `${v} 題`} />} />
        <Bar dataKey="attempts" name="作答題數" fill={BRAND} radius={[4, 4, 0, 0]} maxBarSize={28} />
      </BarChart>
    </ResponsiveContainer>
  )
}

export function AccuracyChart({ data, height = 200 }) {
  const rows = data.map((d) => ({ ...d, day: shortDate(d.date), pct: d.accuracy == null ? null : Math.round(d.accuracy * 100) }))
  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={rows} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <CartesianGrid vertical={false} stroke={GRID} />
        <XAxis dataKey="day" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} />
        <YAxis domain={[0, 100]} unit="%" tick={AXIS} tickLine={false} axisLine={false} />
        <Tooltip content={<Tip format={(v, p) => `${v}%（${p.attempts} 題）`} />} />
        <Line dataKey="pct" name="正確率" stroke={BRAND} strokeWidth={2} dot={{ r: 4, fill: BRAND }} connectNulls={false} isAnimationActive={false} />
      </LineChart>
    </ResponsiveContainer>
  )
}

export function MasteryChart({ kps }) {
  const rows = kps.map((k) => ({ name: k.name.length > 14 ? k.name.slice(0, 13) + '…' : k.name, full: k.name, pct: Math.round(k.mastery * 100), attempts: k.attempts }))
  return (
    <ResponsiveContainer width="100%" height={Math.max(160, rows.length * 32 + 56)}>
      <BarChart data={rows} layout="vertical" margin={{ top: 24, right: 24, left: 8, bottom: 0 }}>
        <CartesianGrid horizontal={false} stroke={GRID} />
        <XAxis type="number" domain={[0, 100]} unit="%" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} />
        <YAxis type="category" dataKey="name" width={130} tick={AXIS} tickLine={false} axisLine={false} />
        <ReferenceLine x={60} stroke="#dc2626" strokeDasharray="4 4" label={{ value: '弱點線 60%', position: 'top', fontSize: 11, fill: '#b91c1c' }} />
        <Tooltip cursor={{ fill: '#f1f5f9' }} content={<Tip format={(v, p) => `${v}%（${p.full}，作答 ${p.attempts} 次）`} />} />
        <Bar dataKey="pct" name="掌握度" fill={BRAND} radius={[0, 4, 4, 0]} maxBarSize={18} />
      </BarChart>
    </ResponsiveContainer>
  )
}
