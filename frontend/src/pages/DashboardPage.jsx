import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router'
import { errorMessage } from '../api/client'
import { useAnalyses, useCreateAnalysis, useLocations } from '../api/analyses'
import { HealthBadge, StatusBadge } from '../components/analysis'
import { formatDate } from '../lib/format'
import ImageDrop from '../components/ImageDrop'
import { Alert, Button, TextField } from '../components/ui'
import { checkImageFile, RULES_TEXT, todayISO } from '../lib/imageFile'

const SLOTS = { single: ['image'], paired: ['image_t1', 'image_t2'] }
const DATE_FIELD = {
  image: 'capture_date',
  image_t1: 'capture_date_t1',
  image_t2: 'capture_date_t2',
}

/** M5 – Image upload dashboard (FR5.2–FR5.5, FR5.8, FR5.10–FR5.12). */
export default function DashboardPage() {
  return (
    <div className="space-y-8">
      <UploadCard />
      <RecentUploads />
    </div>
  )
}

function UploadCard() {
  const navigate = useNavigate()
  const [mode, setMode] = useState('single')
  const [files, setFiles] = useState({})
  const [fileErrors, setFileErrors] = useState({})
  const [formError, setFormError] = useState('')
  const [progress, setProgress] = useState(0)
  const { data: locations = [] } = useLocations()
  const create = useCreateAnalysis(setProgress)
  const {
    register,
    handleSubmit,
    setError,
    getValues,
    formState: { errors },
  } = useForm({
    defaultValues: {
      location: '',
      depth: '',
      capture_date: '',
      capture_date_t1: '',
      capture_date_t2: '',
    },
  })

  const chooseFile = async (slot, file) => {
    setFiles((f) => ({ ...f, [slot]: file }))
    setFileErrors((e) => ({ ...e, [slot]: '' }))
    if (file) {
      const problem = await checkImageFile(file)
      if (problem) setFileErrors((e) => ({ ...e, [slot]: problem }))
    }
  }

  const onSubmit = async (values) => {
    setFormError('')
    const missing = {}
    for (const slot of SLOTS[mode]) if (!files[slot]) missing[slot] = 'Please choose an image.'
    if (Object.keys(missing).length) {
      setFileErrors((e) => ({ ...e, ...missing }))
      return
    }
    if (SLOTS[mode].some((slot) => fileErrors[slot])) return

    const form = new FormData()
    form.append('mode', mode)
    form.append('location', values.location)
    form.append('depth', values.depth)
    for (const slot of SLOTS[mode]) {
      form.append(slot, files[slot])
      form.append(DATE_FIELD[slot], values[DATE_FIELD[slot]])
    }
    setProgress(0)
    create.mutate(form, {
      onSuccess: (analysis) => navigate(`/analyses/${analysis.id}`),
      onError: (error) => {
        const serverErrors = error.response?.data?.errors
        if (!serverErrors) return setFormError(errorMessage(error))
        for (const [field, messages] of Object.entries(serverErrors)) {
          const msg = [].concat(messages)[0]
          if (field in DATE_FIELD) setFileErrors((e) => ({ ...e, [field]: msg }))
          else setError(field, { type: 'server', message: msg })
        }
      },
    })
  }

  const today = todayISO()
  const dateRules = (label) => ({
    required: `${label} is required.`,
    validate: (v) => v <= today || `${label} cannot be in the future.`,
  })

  return (
    <section className="rounded-2xl border border-slate-800 bg-slate-900 p-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold text-slate-100">Analyze reef images</h1>
          <p className="mt-1 text-sm text-slate-400">
            Accepted: {RULES_TEXT}. The original image is always kept unchanged.
          </p>
        </div>
        <div role="tablist" aria-label="Upload type" className="flex rounded-lg bg-slate-950 p-1">
          {[
            ['single', 'Single image'],
            ['paired', 'Image pair (T1 / T2)'],
          ].map(([value, label]) => (
            <button
              key={value}
              type="button"
              role="tab"
              aria-selected={mode === value}
              onClick={() => setMode(value)}
              className={`rounded-md px-3 py-1.5 text-sm font-medium ${
                mode === value ? 'bg-teal-400 text-slate-950' : 'text-slate-300 hover:text-white'
              }`}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} noValidate className="mt-6 space-y-6">
        <Alert>{formError}</Alert>

        {mode === 'single' ? (
          <div className="grid gap-6 md:grid-cols-[2fr_1fr]">
            <ImageDrop
              id="image"
              label="Reef image"
              file={files.image}
              error={fileErrors.image}
              onFile={(f) => chooseFile('image', f)}
            />
            <div className="space-y-4">
              <TextField
                id="capture_date"
                label="Capture date"
                type="date"
                max={today}
                error={errors.capture_date?.message ?? fileErrors.capture_date}
                {...register('capture_date', dateRules('Capture date'))}
              />
              <MetadataFields register={register} errors={errors} locations={locations} />
            </div>
          </div>
        ) : (
          <div className="space-y-6">
            <div className="grid gap-6 md:grid-cols-2">
              {[
                ['image_t1', 'T1 – earlier image', 'capture_date_t1', 'T1 date'],
                ['image_t2', 'T2 – later image', 'capture_date_t2', 'T2 date'],
              ].map(([slot, label, dateField, dateLabel]) => (
                <div key={slot} className="space-y-3">
                  <ImageDrop
                    id={slot}
                    label={label}
                    compact
                    file={files[slot]}
                    error={fileErrors[slot]}
                    onFile={(f) => chooseFile(slot, f)}
                  />
                  <TextField
                    id={dateField}
                    label={dateLabel}
                    type="date"
                    max={today}
                    error={errors[dateField]?.message ?? fileErrors[dateField]}
                    {...register(dateField, {
                      ...dateRules(dateLabel),
                      validate: (v) => {
                        if (v > today) return `${dateLabel} cannot be in the future.`
                        if (
                          slot === 'image_t2' &&
                          getValues('capture_date_t1') &&
                          v <= getValues('capture_date_t1')
                        )
                          return 'The T2 date must be later than the T1 date.'
                        return true
                      },
                    })}
                  />
                </div>
              ))}
            </div>
            <div className="grid gap-4 md:grid-cols-2">
              <MetadataFields register={register} errors={errors} locations={locations} />
            </div>
          </div>
        )}

        <div className="flex items-center justify-end gap-4">
          {create.isPending && (
            <span className="text-sm text-slate-300" role="status">
              Uploading… {progress}%
            </span>
          )}
          <Button type="submit" loading={create.isPending}>
            {mode === 'single' ? 'Upload Reef Image' : 'Initialize Change Detection'}
          </Button>
        </div>
      </form>
    </section>
  )
}

function MetadataFields({ register, errors, locations }) {
  return (
    <>
      <div>
        <TextField
          id="location"
          label="Location"
          list="location-options"
          autoComplete="off"
          placeholder="e.g. Hurghada Reef"
          hint={
            locations.length
              ? 'Pick a previous location or type a new name.'
              : 'Type a location name.'
          }
          error={errors.location?.message}
          {...register('location', {
            validate: (v) => v.trim().length > 0 || 'Location is required.',
            maxLength: { value: 120, message: 'Location must be at most 120 characters.' },
          })}
        />
        <datalist id="location-options">
          {locations.map((l) => (
            <option key={l.id} value={l.name} />
          ))}
        </datalist>
      </div>
      <TextField
        id="depth"
        label="Depth in meters (optional)"
        type="number"
        min="0"
        step="0.1"
        inputMode="decimal"
        error={errors.depth?.message}
        {...register('depth', {
          validate: (v) => v === '' || Number(v) >= 0 || 'Depth cannot be negative.',
        })}
      />
    </>
  )
}

function RecentUploads() {
  const { data, isPending, isError, error } = useAnalyses(6)

  return (
    <section>
      <div className="mb-4 flex items-end justify-between">
        <h2 className="text-lg font-semibold text-slate-100">Recent uploads</h2>
        {data?.total > 0 && (
          <Link to="/analysis" className="text-sm font-medium text-teal-300 hover:underline">
            View All Records
          </Link>
        )}
      </div>
      {isPending && <p className="text-sm text-slate-400">Loading…</p>}
      {isError && <Alert>{errorMessage(error)}</Alert>}
      {data?.analyses.length === 0 && (
        <p className="rounded-2xl border border-dashed border-slate-700 p-8 text-center text-sm text-slate-400">
          No uploads yet. Your analyses will appear here.
        </p>
      )}
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {data?.analyses.map((a) => (
          <li key={a.id}>
            <UploadTile analysis={a} />
          </li>
        ))}
      </ul>
    </section>
  )
}

function UploadTile({ analysis: a }) {
  const cover = a.images[a.images.length - 1] // single image, or T2 for pairs
  const names = a.images.map((i) => i.file_name).join(' → ')
  return (
    <Link
      to={`/analyses/${a.id}`}
      className="group block overflow-hidden rounded-2xl border border-slate-800 bg-slate-900 hover:border-teal-400/60"
    >
      <div className="relative aspect-video bg-slate-950">
        {cover?.thumbnail_url && (
          <img
            src={cover.thumbnail_url}
            alt=""
            loading="lazy"
            className="h-full w-full object-cover"
          />
        )}
        <span className="absolute top-2 left-2">
          <StatusBadge status={a.status} />
        </span>
        {a.mode === 'paired' && (
          <span className="absolute top-2 right-2 rounded-full bg-slate-950/80 px-2 py-0.5 text-xs text-slate-200">
            T1 / T2 pair
          </span>
        )}
      </div>
      <div className="space-y-1 p-4">
        <p className="truncate text-sm font-medium text-slate-100" title={names}>
          {names}
        </p>
        <p className="text-xs text-slate-400">
          {a.location} · {formatDate(cover.capture_date)}
        </p>
        <div className="flex items-center justify-between pt-1">
          <HealthBadge arhs={a.arhs} />
          <span aria-hidden="true" className="text-slate-400 group-hover:text-teal-300">
            →
          </span>
        </div>
      </div>
    </Link>
  )
}
