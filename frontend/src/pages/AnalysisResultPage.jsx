import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { errorMessage } from '../api/client'
import { useAnalysis, useRetryAnalysis } from '../api/analyses'
import { CoverageBars, HealthBadge, StatusBadge } from '../components/analysis'
import { formatDate } from '../lib/format'
import { Alert, Button } from '../components/ui'

const STEPS = ['queued', 'processing', 'completed']

/**
 * Job status (FR5.8) and, once completed, a first view of the results.
 * The full single-image page (M6) and change view (M7) are built in Phases 3 and 4.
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
          <p className="text-sm text-slate-400">
            {a.images.map((i) => `${i.file_name} (${formatDate(i.capture_date)})`).join(' → ')}
            {a.images[0].depth_m != null && ` · ${a.images[0].depth_m} m deep`}
          </p>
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
      ) : (
        <Results analysis={a} />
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

function Results({ analysis }) {
  return (
    <div className="space-y-6">
      {analysis.model_name?.startsWith('stub') && (
        <Alert kind="info">
          Preview results from a placeholder model (colour rules). The trained segmentation model
          and the ARHS score will replace this.
        </Alert>
      )}
      <div className={`grid gap-6 ${analysis.images.length > 1 ? 'lg:grid-cols-2' : ''}`}>
        {analysis.images.map((image) => (
          <ImageResult key={image.role} image={image} />
        ))}
      </div>
    </div>
  )
}

function ImageResult({ image }) {
  const [showOverlay, setShowOverlay] = useState(true)
  const title = { single: 'Segmentation', t1: 'T1 – earlier', t2: 'T2 – later' }[image.role]
  return (
    <section className="grid gap-6 rounded-2xl border border-slate-800 bg-slate-900 p-6 md:grid-cols-[3fr_2fr]">
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold text-slate-100">{title}</h2>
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
          alt={showOverlay ? `${title} with class overlay` : `${title} image`}
          className="w-full rounded-xl"
        />
      </div>
      <div>
        <h3 className="mb-3 text-sm font-semibold text-slate-300">Class coverage</h3>
        <CoverageBars coverage={image.coverage} />
      </div>
    </section>
  )
}
