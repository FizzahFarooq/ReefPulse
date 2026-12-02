import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { errorMessage } from '../api/client'
import { useAnalysis, useRetryAnalysis } from '../api/analyses'
import ArhsGauge from '../components/ArhsGauge'
import { CoverageBars, HealthBadge, StatusBadge } from '../components/analysis'
import { Alert, Button } from '../components/ui'
import { formatDate } from '../lib/format'

const STEPS = ['queued', 'processing', 'completed']

/**
 * Job status (FR5.8) and results: M6 for single images. Pairs show both segmentations until the
 * change view (M7) is built in Phase 4.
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
          : 'Segmenting your image… this usually takes under a minute.'}{' '}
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

/** Pairs: both segmentations for now; change map + 4-weight ARHS arrive with M7 (Phase 4). */
function PairResult({ analysis: a }) {
  return (
    <div className="space-y-6">
      <PlaceholderNotice analysis={a} />
      <Alert kind="info">
        Both images are segmented. The change map and the pair health score are added in the next
        phase.
      </Alert>
      <div className="grid gap-6 lg:grid-cols-2">
        {a.images.map((image) => (
          <Card key={image.role} title={image.role === 't1' ? 'T1 – earlier' : 'T2 – later'}>
            <img src={image.urls.overlay} alt="" className="mb-4 w-full rounded-xl" />
            <p className="mb-3 text-sm text-slate-400">{formatDate(image.capture_date)}</p>
            <CoverageBars coverage={image.coverage} />
          </Card>
        ))}
      </div>
      <Link
        to={`/analyses/${a.id}/segmentation`}
        className="inline-block text-sm font-medium text-teal-300 hover:underline"
      >
        Open detailed segmentation viewer →
      </Link>
    </div>
  )
}
