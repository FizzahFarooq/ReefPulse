import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { errorMessage } from '../api/client'
import { useAnalysis, useClasses, useModelInfo } from '../api/analyses'
import { CoverageBars } from '../components/analysis'
import { Alert } from '../components/ui'

const VIEWS = [
  ['overlay', 'Overlay View'],
  ['mask_color', 'Mask Only'],
  ['original', 'Original'],
]
const METRICS = [
  ['mean_iou', 'Mean IoU'],
  ['mean_dice', 'Dice Score'],
  ['pixel_accuracy', 'Pixel Accuracy'],
]

/** M8 – Semantic segmentation viewer (FR8.1–FR8.4). Loads saved results, never reprocesses. */
export default function SegmentationViewerPage() {
  const { id } = useParams()
  const { data: a, isPending, isError, error } = useAnalysis(id)
  const [view, setView] = useState('overlay')
  const [role, setRole] = useState(null)

  if (isPending) return <p className="text-slate-400">Loading…</p>
  if (isError)
    return (
      <Alert>
        {error.response?.status === 404 ? 'This analysis does not exist.' : errorMessage(error)}
      </Alert>
    )
  if (a.status !== 'completed')
    return <Alert kind="info">The segmentation is shown once the analysis has completed.</Alert>

  const image = a.images.find((i) => i.role === role) ?? a.images[a.images.length - 1]

  return (
    <div className="space-y-6">
      <div>
        <Link to={`/analyses/${a.id}`} className="text-sm text-teal-300 hover:underline">
          ← Back to results
        </Link>
        <h1 className="mt-2 text-2xl font-semibold text-slate-100">Semantic segmentation</h1>
        <p className="text-sm text-slate-400">
          {a.location} · {image.file_name}
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-[3fr_1fr]">
        <section className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900 p-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <Segmented label="View" options={VIEWS} value={view} onChange={setView} />
            {a.images.length > 1 && (
              <Segmented
                label="Image"
                options={a.images.map((i) => [i.role, i.role.toUpperCase()])}
                value={image.role}
                onChange={setRole}
              />
            )}
          </div>
          <img
            src={image.urls[view]}
            alt={`${VIEWS.find(([v]) => v === view)[1]} of ${image.file_name}`}
            className="w-full rounded-xl"
          />
          {view === 'original' && (
            <p className="text-xs text-slate-400">The original upload, never modified.</p>
          )}
        </section>

        <aside className="space-y-6">
          <Legend />
          <section className="rounded-2xl border border-slate-800 bg-slate-900 p-6">
            <h2 className="mb-3 font-semibold text-slate-100">Coverage</h2>
            <CoverageBars coverage={image.coverage} />
          </section>
        </aside>
      </div>

      <ModelMetrics modelName={a.model_name} />
    </div>
  )
}

function Segmented({ label, options, value, onChange }) {
  return (
    <div role="radiogroup" aria-label={label} className="flex rounded-lg bg-slate-950 p-1">
      {options.map(([v, text]) => (
        <button
          key={v}
          type="button"
          role="radio"
          aria-checked={value === v}
          onClick={() => onChange(v)}
          className={`rounded-md px-3 py-1.5 text-sm font-medium ${
            value === v ? 'bg-teal-400 text-slate-950' : 'text-slate-300 hover:text-white'
          }`}
        >
          {text}
        </button>
      ))}
    </div>
  )
}

/** FR8.2 – all classes with their fixed colours. */
function Legend() {
  const { data: classes } = useClasses()
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900 p-6">
      <h2 className="mb-3 font-semibold text-slate-100">Class legend</h2>
      <ul className="space-y-2">
        {classes?.map((c) => (
          <li key={c.key} className="flex items-center gap-3 text-sm text-slate-200">
            <span
              className="h-4 w-4 rounded ring-1 ring-white/20"
              style={{ backgroundColor: c.color }}
              aria-hidden="true"
            />
            {c.name}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** FR8.3 – metrics from the model's Coralscapes test-split evaluation, not from this image. */
function ModelMetrics({ modelName }) {
  const { data } = useModelInfo()
  const metrics = data?.test_metrics
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900 p-6">
      <h2 className="font-semibold text-slate-100">Model evaluation</h2>
      <p className="mt-1 text-sm text-slate-400">
        Measured on the CoralscapesV2 test set – uploaded images have no ground truth, so these are
        not computed per image. Model: {modelName ?? 'unknown'}.
      </p>
      <div className="mt-4 grid gap-4 sm:grid-cols-3">
        {METRICS.map(([key, label]) => (
          <div key={key} className="rounded-xl bg-slate-950 p-4">
            <p className="text-xs font-medium tracking-wide text-slate-400 uppercase">{label}</p>
            <p className="mt-1 text-2xl font-semibold text-slate-100">
              {metrics?.[key] != null ? `${(metrics[key] * 100).toFixed(1)}%` : '–'}
            </p>
          </div>
        ))}
      </div>
      {!metrics && (
        <p className="mt-3 text-xs text-slate-400">
          Not available yet: the placeholder model has no evaluation. Values appear once the trained
          model is in use.
        </p>
      )}
    </section>
  )
}
