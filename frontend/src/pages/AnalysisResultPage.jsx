import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { errorMessage } from '../api/client'
import { useAnalysis, useClasses, useModelInfo, useRetryAnalysis } from '../api/analyses'
import ArhsGauge from '../components/ArhsGauge'
import { CoverageBars, HealthBadge, StatusBadge } from '../components/analysis'
import { Alert, Button } from '../components/ui'
import { formatDate } from '../lib/format'

const STEPS = ['queued', 'processing', 'completed']

/**
 * Job status (FR5.8) and results: M6 for single images, M7 (change detection) for pairs.
 */
export default function AnalysisResultPage() {
  const { id } = useParams()
  const { data: a, isPending, isError, error } = useAnalysis(id)

  if (isPending) return <p className="text-slate-400">Loading…</p>
  if (isError)
    return (
      <Alert>
        {error.response?.status === 404 ? 'This analysis does not exist.' : errorMessage(error)}
      </Alert>
    )

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <Link to="/dashboard" className="text-sm text-teal-300 hover:underline">
            ← Dashboard
          </Link>
          <h1 className="mt-2 text-2xl font-semibold text-slate-100">
            {a.mode === 'paired' ? 'Change detection' : 'Reef analysis'} · {a.location}
          </h1>
          <p className="text-sm text-slate-400">{a.images.map((i) => i.file_name).join(' → ')}</p>
        </div>
        <div className="flex items-center gap-2">
          <StatusBadge status={a.status} />
          {a.status === 'completed' && <HealthBadge arhs={a.arhs} />}
        </div>
      </div>

      {a.status === 'failed' ? (
        <Failed analysis={a} />
      ) : a.status !== 'completed' ? (
        <Progress status={a.status} />
      ) : a.mode === 'single' ? (
        <SingleResult analysis={a} />
      ) : (
        <PairResult analysis={a} />
      )}
    </div>
  )
}

function Progress({ status }) {
  const current = STEPS.indexOf(status)
  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900 p-8" aria-live="polite">
      <ol className="flex items-center gap-3">
        {STEPS.map((step, i) => (
          <li key={step} className="flex flex-1 items-center gap-3">
            <span
              className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-sm font-semibold ${
                i < current
                  ? 'bg-teal-400 text-slate-950'
                  : i === current
                    ? 'animate-pulse bg-sky-400 text-slate-950'
                    : 'bg-slate-800 text-slate-400'
              }`}
            >
              {i + 1}
            </span>
            <span className={i <= current ? 'text-slate-100' : 'text-slate-400'}>
              {step[0].toUpperCase() + step.slice(1)}
            </span>
            {i < STEPS.length - 1 && <span className="h-px flex-1 bg-slate-700" />}
          </li>
        ))}
      </ol>
      <p className="mt-6 text-sm text-slate-300">
        {status === 'queued'
          ? 'Your images are uploaded and waiting for the analysis to start.'
          : 'Analysing your images… this usually takes under a minute.'}{' '}
        This page updates by itself.
      </p>
    </section>
  )
}

function Failed({ analysis }) {
  const retry = useRetryAnalysis(analysis.id)
  return (
    <section className="space-y-4 rounded-2xl border border-red-500/40 bg-slate-900 p-6">
      <Alert>{analysis.error_message ?? 'The analysis could not be completed.'}</Alert>
      {retry.isError && <Alert>{errorMessage(retry.error)}</Alert>}
      <p className="text-sm text-slate-300">
        Your images and details are saved, so you can try again without uploading them again.
      </p>
      <Button onClick={() => retry.mutate()} loading={retry.isPending}>
        Try again
      </Button>
    </section>
  )
}

function Card({ title, children, className = '' }) {
  return (
    <section className={`rounded-2xl border border-slate-800 bg-slate-900 p-6 ${className}`}>
      {title && <h2 className="mb-4 font-semibold text-slate-100">{title}</h2>}
      {children}
    </section>
  )
}

function PlaceholderNotice({ analysis }) {
  if (!analysis.model_name?.startsWith('stub')) return null
  return (
    <Alert kind="info">
      These results come from a placeholder model (simple colour rules), so the coverage and ARHS
      are only a preview. The trained segmentation model will replace it.
    </Alert>
  )
}

/** M6 – single image results (FR6.1–FR6.7). */
function SingleResult({ analysis: a }) {
  const image = a.images[0]
  const [showOverlay, setShowOverlay] = useState(true)
  return (
    <div className="space-y-6">
      <PlaceholderNotice analysis={a} />
      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold text-slate-100">Analyzed image</h2>
            <label className="flex items-center gap-2 text-sm text-slate-300">
              <input
                type="checkbox"
                checked={showOverlay}
                onChange={(e) => setShowOverlay(e.target.checked)}
                className="h-4 w-4 accent-teal-400"
              />
              Show overlay
            </label>
          </div>
          <img
            src={showOverlay ? image.urls.overlay : image.urls.preprocessed}
            alt={showOverlay ? 'Reef image with segmentation overlay' : 'Reef image'}
            className="w-full rounded-xl"
          />
          <Link
            to={`/analyses/${a.id}/segmentation`}
            className="mt-4 inline-block text-sm font-medium text-teal-300 hover:underline"
          >
            Open detailed segmentation viewer →
          </Link>
        </Card>

        <div className="space-y-6">
          <Card title="Automated Reef Health Score">
            {a.arhs ? (
              <>
                <ArhsGauge score={a.arhs.score} category={a.arhs.category} />
                <PreviousScore previous={a.previous} />
                <ScoreExplanation arhs={a.arhs} />
              </>
            ) : (
              <p className="text-sm text-slate-400">No score is available for this analysis.</p>
            )}
          </Card>
          <Card title="Coral composition">
            <CoverageBars coverage={image.coverage} />
          </Card>
        </div>
      </div>
      <Details analysis={a} image={image} />
    </div>
  )
}

function PreviousScore({ previous }) {
  if (!previous)
    return (
      <p className="mt-4 text-center text-sm text-slate-400">
        First analysis at this location – no earlier score to compare with.
      </p>
    )
  const { delta } = previous
  const text = delta > 0 ? `up ${delta} points` : delta < 0 ? `down ${-delta} points` : 'unchanged'
  const style = delta > 0 ? 'text-emerald-300' : delta < 0 ? 'text-red-300' : 'text-slate-300'
  return (
    <p className="mt-4 text-center text-sm text-slate-300">
      <span className={`font-semibold ${style}`}>
        {delta > 0 ? '▲' : delta < 0 ? '▼' : '='} {text}
      </span>{' '}
      since{' '}
      <Link to={`/analyses/${previous.analysis_id}`} className="text-teal-300 hover:underline">
        {formatDate(previous.observed_at)}
      </Link>{' '}
      (was {previous.score})
    </p>
  )
}

const COMPONENT_LABELS = {
  coral_cover: 'Live coral cover',
  healthy_coral: 'Share of coral that is healthy',
  low_algae: 'Low algae cover',
  change: 'Change since T1',
}

function ScoreExplanation({ arhs }) {
  const d = arhs.details
  if (!d?.components) return null
  return (
    <details className="mt-4 rounded-lg bg-slate-950 p-3 text-sm text-slate-300">
      <summary className="cursor-pointer font-medium text-slate-200">
        How is this score calculated?
      </summary>
      <p className="mt-2 text-xs text-slate-400">
        Based on the reef floor only (water and fish are left out). Each part is scored from 0 to 1
        and weighted:
      </p>
      <table className="mt-2 w-full text-xs">
        <tbody>
          {Object.entries(d.weights).map(([k, w]) => (
            <tr key={k} className="border-t border-slate-800">
              <td className="py-1">{COMPONENT_LABELS[k] ?? k}</td>
              <td className="py-1 text-right font-mono">
                {d.components[k].toFixed(2)} × {w}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-2 text-xs text-slate-400">Formula version: {d.version}</p>
    </details>
  )
}

/** FR6.5 – only what the user entered at upload. */
function Details({ analysis, image }) {
  const tiles = [
    ['Location', analysis.location],
    ['Capture date', formatDate(image.capture_date)],
    ['Depth', image.depth_m != null ? `${image.depth_m} m` : 'Not given'],
  ]
  return (
    <dl className="grid gap-4 sm:grid-cols-3">
      {tiles.map(([label, value]) => (
        <div key={label} className="rounded-2xl border border-slate-800 bg-slate-900 p-4">
          <dt className="text-xs font-medium tracking-wide text-slate-400 uppercase">{label}</dt>
          <dd className="mt-1 text-lg font-semibold text-slate-100">{value}</dd>
        </div>
      ))}
    </dl>
  )
}

const CHANGE_METRICS = [
  ['change_accuracy', 'Change Accuracy'],
  ['kappa', 'Kappa Coefficient'],
]

/** M7 – Temporal change detection view (FR7.1–FR7.7, FR7.10). */
function PairResult({ analysis: a }) {
  const [t1, t2] = a.images
  const ch = a.change
  const [showOverlay, setShowOverlay] = useState(false)
  if (!ch) return <Alert>The change results of this pair are not available.</Alert>
  const legend = Object.fromEntries(ch.legend.map((l) => [l.key, l]))

  return (
    <div className="space-y-6">
      <PlaceholderNotice analysis={a} />

      <Card>
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-semibold text-slate-100">T1 and T2 side by side</h2>
          <label className="flex items-center gap-2 text-sm text-slate-300">
            <input
              type="checkbox"
              checked={showOverlay}
              onChange={(e) => setShowOverlay(e.target.checked)}
              className="h-4 w-4 accent-teal-400"
            />
            Show segmentation
          </label>
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          {[
            [t1, 'T1 – earlier', showOverlay ? t1.urls.overlay : t1.urls.preprocessed],
            [t2, 'T2 – later (aligned to T1)', showOverlay ? t2.urls.overlay : t2.urls.aligned],
          ].map(([img, label, src]) => (
            <figure key={img.role}>
              <img src={src} alt={`${label} image`} className="w-full rounded-xl" />
              <figcaption className="mt-2 flex justify-between text-sm">
                <span className="font-medium text-slate-200">{label}</span>
                <span className="text-slate-400">{formatDate(img.capture_date)}</span>
              </figcaption>
            </figure>
          ))}
        </div>
        {ch.compared_area_percent < 99.5 && (
          <p className="mt-3 text-xs text-slate-400">
            The camera moved between the two photos. Changes are measured on the{' '}
            {ch.compared_area_percent.toFixed(0)}% of the scene that both images show.
          </p>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-[3fr_2fr]">
        <Card title="Change heatmap">
          <img
            src={ch.heatmap_url}
            alt="Change heatmap: red degraded, green recovered, blue new growth, grey stable"
            className="w-full rounded-xl"
          />
          <ul className="mt-3 flex flex-wrap gap-4 text-sm text-slate-300">
            {ch.legend.map((l) => (
              <li key={l.key} className="flex items-center gap-2">
                <span
                  className="h-3 w-3 rounded-sm ring-1 ring-white/20"
                  style={{ backgroundColor: l.color }}
                  aria-hidden="true"
                />
                {l.name}
              </li>
            ))}
          </ul>
        </Card>

        <div className="space-y-6">
          <ChangeRate change={ch} />
          <Card title="Pair health score (ARHS)">
            {a.arhs ? (
              <>
                <ArhsGauge score={a.arhs.score} category={a.arhs.category} />
                <PreviousScore previous={a.previous} />
                <ScoreExplanation arhs={a.arhs} />
              </>
            ) : (
              <p className="text-sm text-slate-400">No score is available for this analysis.</p>
            )}
          </Card>
        </div>
      </div>

      <dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Area statistics">
        {['degraded', 'recovered', 'new_growth', 'stable'].map((k) => (
          <div
            key={k}
            className="rounded-2xl border border-slate-800 bg-slate-900 p-4"
            style={{ borderTopColor: legend[k].color, borderTopWidth: 4 }}
          >
            <dt className="text-xs font-medium tracking-wide text-slate-400 uppercase">
              {legend[k].name}
            </dt>
            <dd className="mt-1 text-2xl font-semibold text-slate-100">
              {ch.area_percent[k].toFixed(1)}%
            </dd>
            <dd className="text-xs text-slate-400">of the image area</dd>
          </div>
        ))}
      </dl>

      <div className="grid gap-6 lg:grid-cols-2">
        <Transitions change={ch} />
        <ChangeMetrics />
      </div>

      <Link
        to={`/analyses/${a.id}/segmentation`}
        className="inline-block text-sm font-medium text-teal-300 hover:underline"
      >
        Open detailed segmentation viewer (T1 / T2) →
      </Link>
    </div>
  )
}

/** FR7.4 – Change Rate with an arrow for the direction of the net change. */
function ChangeRate({ change: ch }) {
  const net = ch.net_change
  const down = net < 0
  const style = down ? 'text-red-300' : net > 0 ? 'text-emerald-300' : 'text-slate-300'
  return (
    <Card title="Overall change rate">
      <p className="text-4xl font-semibold text-slate-100">{ch.change_rate.toFixed(1)}%</p>
      <p className="mt-1 text-sm text-slate-400">of the image area changed between T1 and T2</p>
      <p className={`mt-3 text-sm font-semibold ${style}`}>
        <span aria-hidden="true">{down ? '▼' : net > 0 ? '▲' : '='}</span>{' '}
        {down ? 'Net decline' : net > 0 ? 'Net improvement' : 'No net change'} ({net > 0 ? '+' : ''}
        {net.toFixed(1)}%)
      </p>
      <p className="mt-1 text-xs text-slate-400">Net change = recovered % − degraded %.</p>
    </Card>
  )
}

/** FR7.5 – main class transitions, full matrix on demand. */
function Transitions({ change: ch }) {
  const { data: classes } = useClasses()
  const byKey = Object.fromEntries((classes ?? []).map((c) => [c.key, c]))
  const Swatch = ({ k }) => (
    <span
      className="inline-block h-3 w-3 rounded-sm ring-1 ring-white/20"
      style={{ backgroundColor: byKey[k]?.color }}
      aria-hidden="true"
    />
  )
  const m = ch.transition_matrix
  return (
    <Card title="Main class transitions">
      {ch.main_transitions.length === 0 ? (
        <p className="text-sm text-slate-400">No class changed on more than 0.05% of the area.</p>
      ) : (
        <ul className="space-y-2 text-sm">
          {ch.main_transitions.map((t) => (
            <li key={`${t.from}-${t.to}`} className="flex items-center justify-between gap-2">
              <span className="flex items-center gap-2 text-slate-200">
                <Swatch k={t.from} /> {t.from_name} <span className="text-slate-500">→</span>
                <Swatch k={t.to} /> {t.to_name}
              </span>
              <span className="font-mono text-slate-300">{t.percent.toFixed(1)}%</span>
            </li>
          ))}
        </ul>
      )}
      <details className="mt-4 text-sm text-slate-300">
        <summary className="cursor-pointer font-medium text-slate-200">
          Full transition matrix (% of area)
        </summary>
        <div className="mt-2 overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr>
                <th className="p-1 text-left text-slate-400">T1 ↓ / T2 →</th>
                {m.classes.map((k) => (
                  <th key={k} className="p-1 text-right font-medium text-slate-300">
                    {byKey[k]?.name ?? k}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {m.percent.map((row, i) => (
                <tr key={m.classes[i]} className="border-t border-slate-800">
                  <th className="p-1 text-left font-medium text-slate-300">
                    {byKey[m.classes[i]]?.name ?? m.classes[i]}
                  </th>
                  {row.map((v, j) => (
                    <td
                      key={j}
                      className={`p-1 text-right font-mono ${i === j ? 'text-slate-500' : 'text-slate-200'}`}
                    >
                      {v.toFixed(1)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>
    </Card>
  )
}

/** FR7.7 – model-level change metrics, always labelled with the type of pairs (CON-17). */
function ChangeMetrics() {
  const { data: model } = useModelInfo()
  const groups = Object.values(model?.change_metrics ?? {})
  return (
    <Card title="Change detection accuracy (model)">
      {groups.length === 0 ? (
        <p className="text-sm text-slate-400">
          The change detection model has not been evaluated yet.
        </p>
      ) : (
        <div className="space-y-4">
          {groups.map((g) => (
            <div key={g.label}>
              <p className="mb-2 text-xs font-semibold tracking-wide text-slate-400 uppercase">
                {g.label} pairs{g.pairs ? ` · ${g.pairs} pairs` : ''}
              </p>
              <dl className="grid grid-cols-2 gap-3">
                {CHANGE_METRICS.map(([k, label]) => (
                  <div key={k} className="rounded-xl bg-slate-950 p-3">
                    <dt className="text-xs text-slate-400">{label}</dt>
                    <dd className="text-xl font-semibold text-slate-100">
                      {g[k] != null ? g[k].toFixed(2) : '–'}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ))}
          <p className="text-xs text-slate-400">
            Measured during validation, not on this image pair. Synthetic pairs are perfectly
            aligned and only simulate bleaching, so their scores run higher than on real pairs.
          </p>
        </div>
      )}
    </Card>
  )
}
