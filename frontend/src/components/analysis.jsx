/* Shared pieces for upload lists and result pages. Status is always shown as text (USE-8). */

const STATUS = {
  queued: { label: 'Queued', style: 'bg-slate-700 text-slate-100', icon: '○' },
  processing: { label: 'Processing', style: 'bg-sky-500/20 text-sky-200', icon: '◔' },
  completed: { label: 'Completed', style: 'bg-emerald-500/20 text-emerald-200', icon: '✓' },
  failed: { label: 'Failed', style: 'bg-red-500/20 text-red-200', icon: '✕' },
}

export function StatusBadge({ status }) {
  const s = STATUS[status] ?? STATUS.queued
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${s.style}`}
    >
      <span aria-hidden="true">{s.icon}</span>
      {s.label}
    </span>
  )
}

const HEALTH = {
  healthy: { label: 'Healthy', style: 'bg-emerald-500/20 text-emerald-200' },
  moderate: { label: 'Moderate', style: 'bg-amber-500/20 text-amber-200' },
  critical: { label: 'Critical', style: 'bg-red-500/20 text-red-200' },
}

/** ARHS score + Healthy/Moderate/Critical label (score arrives in Phase 3). */
export function HealthBadge({ arhs }) {
  if (!arhs) return <span className="text-xs text-slate-400">ARHS pending</span>
  const h = HEALTH[arhs.category]
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold ${h.style}`}
    >
      ARHS {Math.round(arhs.score)} · {h.label}
    </span>
  )
}

/** Class coverage as labelled bars, colours from the API (UI-4). */
export function CoverageBars({ coverage }) {
  return (
    <ul className="space-y-2">
      {coverage.map((c) => (
        <li key={c.key}>
          <div className="flex items-center justify-between text-sm">
            <span className="flex items-center gap-2 text-slate-200">
              <span
                className="h-3 w-3 rounded-sm ring-1 ring-white/20"
                style={{ backgroundColor: c.color }}
                aria-hidden="true"
              />
              {c.name}
            </span>
            <span className="font-mono text-slate-300">{c.percent.toFixed(1)}%</span>
          </div>
          <div className="mt-1 h-2 rounded-full bg-slate-800">
            <div
              className="h-2 rounded-full"
              style={{ width: `${Math.min(c.percent, 100)}%`, backgroundColor: c.color }}
            />
          </div>
        </li>
      ))}
    </ul>
  )
}
