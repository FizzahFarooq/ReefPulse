import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import App from '../App'
import { api } from '../api/client'

vi.mock('../api/client', async (importOriginal) => {
  const actual = await importOriginal()
  return { ...actual, api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() } }
})
// the browser image decoder is not available in jsdom
vi.mock('../lib/imageFile', async (importOriginal) => ({
  ...(await importOriginal()),
  checkImageFile: vi.fn(async () => ''),
}))

const user = {
  id: 1,
  full_name: 'Eman Mansoor',
  email: 'eman@example.com',
  organization: 'Reef Lab',
}
const httpError = (status, data) => Object.assign(new Error('http'), { response: { status, data } })

const coverage = [
  { key: 'live_coral', name: 'Live coral', color: '#2ecc71', percent: 40 },
  { key: 'others', name: 'Others', color: '#34495e', percent: 60 },
]
const image = {
  role: 'single',
  file_name: 'reef.jpg',
  capture_date: '2025-03-01',
  depth_m: 6,
  thumbnail_url: '/api/analyses/a1/images/single/thumbnail',
  urls: { overlay: '/o.jpg', preprocessed: '/p.jpg' },
  coverage,
}
const analysis = (over = {}) => ({
  id: 'a1',
  mode: 'single',
  status: 'completed',
  location: 'Hurghada Reef',
  error_message: null,
  model_name: 'stub-colour-rules',
  arhs: null,
  images: [image],
  ...over,
})

function serve(routes) {
  api.get.mockImplementation((url) => {
    if (url === '/auth/me') return Promise.resolve({ data: { user } })
    if (url in routes) return Promise.resolve({ data: routes[url] })
    return Promise.reject(httpError(404, { message: 'Not found.' }))
  })
}

function renderAt(path) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => vi.clearAllMocks())

describe('dashboard (M5)', () => {
  beforeEach(() =>
    serve({
      '/analyses': { analyses: [analysis()], total: 1 },
      '/locations': { locations: [{ id: 1, name: 'Hurghada Reef' }] },
    }),
  )

  it('shows the upload rules and recent uploads', async () => {
    renderAt('/dashboard')
    expect(
      await screen.findByText(/JPEG or PNG · up to 20 MB · at least 512 × 512 px/, {
        selector: 'p.mt-1.text-sm',
      }),
    ).toBeInTheDocument()
    const card = await screen.findByRole('link', { name: /reef\.jpg/ })
    expect(card).toHaveAttribute('href', '/analyses/a1')
    expect(card).toHaveTextContent('Completed')
    expect(card).toHaveTextContent('Hurghada Reef')
    expect(card).toHaveTextContent('ARHS pending')
  })

  it('requires an image, a location and a date before uploading', async () => {
    renderAt('/dashboard')
    fireEvent.click(await screen.findByRole('button', { name: 'Upload Reef Image' }))
    expect(await screen.findByText('Capture date is required.')).toBeInTheDocument()
    expect(screen.getByText('Location is required.')).toBeInTheDocument()
    expect(api.post).not.toHaveBeenCalled()
  })

  it('switches to paired mode with T1/T2 slots', async () => {
    renderAt('/dashboard')
    fireEvent.click(await screen.findByRole('tab', { name: /Image pair/ }))
    expect(screen.getByText('T1 – earlier image')).toBeInTheDocument()
    expect(screen.getByText('T2 – later image')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Initialize Change Detection' })).toBeInTheDocument()
  })

  it('sends the form and shows server file errors beside the file', async () => {
    api.post.mockRejectedValue(
      httpError(400, {
        errors: { image: ['This image is 400 × 300 px. Images must be at least 512 × 512 px.'] },
      }),
    )
    renderAt('/dashboard')
    const input = await screen.findByTestId('image')
    fireEvent.change(input, {
      target: { files: [new File(['x'], 'small.jpg', { type: 'image/jpeg' })] },
    })
    expect(await screen.findByText('small.jpg')).toBeInTheDocument()
    fireEvent.input(screen.getByLabelText('Capture date'), { target: { value: '2025-01-01' } })
    fireEvent.input(screen.getByLabelText('Location'), { target: { value: 'Reef A' } })
    fireEvent.click(screen.getByRole('button', { name: 'Upload Reef Image' }))

    expect(await screen.findByText(/This image is 400 × 300 px/)).toBeInTheDocument()
    const form = api.post.mock.calls[0][1]
    expect(form.get('mode')).toBe('single')
    expect(form.get('location')).toBe('Reef A')
    expect(form.get('capture_date')).toBe('2025-01-01')
    expect(form.get('image').name).toBe('small.jpg')
    expect(screen.getByLabelText('Location')).toHaveValue('Reef A') // input kept (USE-6)
  })
})

describe('analysis status page', () => {
  it('shows the M6 results: gauge, label, coverage, details and comparison', async () => {
    serve({
      '/analyses/a1': {
        analysis: analysis({
          arhs: {
            score: 72,
            category: 'healthy',
            details: {
              version: 'v',
              weights: { coral_cover: 0.5 },
              components: { coral_cover: 0.8 },
            },
          },
          previous: {
            analysis_id: 'a0',
            score: 65,
            category: 'moderate',
            observed_at: '2024-11-01',
            delta: 7,
          },
        }),
      },
    })
    renderAt('/analyses/a1')
    expect(
      await screen.findByRole('img', { name: 'ARHS 72 out of 100, Healthy' }),
    ).toBeInTheDocument()
    expect(screen.getByText('Coral composition')).toBeInTheDocument()
    expect(screen.getByText('40.0%')).toBeInTheDocument()
    expect(screen.getByText(/up 7 points/)).toBeInTheDocument()
    expect(screen.getByText('(was 65)', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('6 m')).toBeInTheDocument()
    expect(screen.getByText(/placeholder model/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /segmentation viewer/ })).toHaveAttribute(
      'href',
      '/analyses/a1/segmentation',
    )
  })

  it('says when it is the first analysis at a location', async () => {
    serve({
      '/analyses/a1': {
        analysis: analysis({ arhs: { score: 30, category: 'critical' }, previous: null }),
      },
    })
    renderAt('/analyses/a1')
    expect(await screen.findByText('Critical', { selector: 'figcaption span' })).toBeInTheDocument()
    expect(screen.getByText(/First analysis at this location/)).toBeInTheDocument()
  })

  it('shows progress while queued', async () => {
    serve({ '/analyses/a1': { analysis: analysis({ status: 'queued' }) } })
    renderAt('/analyses/a1')
    expect(await screen.findByText(/waiting for the analysis to start/)).toBeInTheDocument()
  })

  it('lets the user resubmit a failed analysis in one click (REL-10)', async () => {
    serve({
      '/analyses/a1': {
        analysis: analysis({
          status: 'failed',
          error_message: 'The analysis could not be completed. Please try again.',
        }),
      },
    })
    api.post.mockResolvedValue({ data: { analysis: analysis({ status: 'queued' }) } })
    renderAt('/analyses/a1')
    expect(await screen.findByText(/could not be completed/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Try again' }))
    await waitFor(() => expect(api.post).toHaveBeenCalledWith('/analyses/a1/retry'))
    expect(await screen.findByText(/waiting for the analysis to start/)).toBeInTheDocument()
  })

  it('says when an analysis does not exist', async () => {
    serve({})
    renderAt('/analyses/missing')
    expect(await screen.findByText('This analysis does not exist.')).toBeInTheDocument()
  })
})

describe('segmentation viewer (M8)', () => {
  const classes = [
    { key: 'live_coral', name: 'Live coral', color: '#2ecc71' },
    { key: 'algae', name: 'Algae', color: '#808e1b' },
  ]
  const withUrls = {
    ...image,
    urls: { overlay: '/o.jpg', mask_color: '/m.png', original: '/orig.jpg' },
  }

  it('switches views and shows the legend and placeholder metrics', async () => {
    serve({
      '/analyses/a1': { analysis: analysis({ images: [withUrls] }) },
      '/classes': { classes },
      '/model': { segmenter: 'stub', placeholder: true, test_metrics: null },
    })
    renderAt('/analyses/a1/segmentation')
    const img = await screen.findByRole('img', { name: /Overlay View of reef.jpg/ })
    expect(img).toHaveAttribute('src', '/o.jpg')
    fireEvent.click(screen.getByRole('radio', { name: 'Mask Only' }))
    expect(screen.getByRole('img', { name: /Mask Only/ })).toHaveAttribute('src', '/m.png')
    fireEvent.click(screen.getByRole('radio', { name: 'Original' }))
    expect(screen.getByRole('img', { name: /Original/ })).toHaveAttribute('src', '/orig.jpg')
    expect(await screen.findByText('Algae')).toBeInTheDocument()
    expect(await screen.findByText(/placeholder model has no evaluation/)).toBeInTheDocument()
  })

  it('shows the test-set metrics of a trained model', async () => {
    serve({
      '/analyses/a1': {
        analysis: analysis({ images: [withUrls], model_name: 'baseline (epoch 41)' }),
      },
      '/classes': { classes },
      '/model': {
        segmenter: 'model',
        placeholder: false,
        test_metrics: { mean_iou: 0.634, mean_dice: 0.741, pixel_accuracy: 0.885 },
      },
    })
    renderAt('/analyses/a1/segmentation')
    expect(await screen.findByText('63.4%')).toBeInTheDocument()
    expect(screen.getByText('74.1%')).toBeInTheDocument()
    expect(screen.getByText('88.5%')).toBeInTheDocument()
  })

  it('offers a T1/T2 selector for pairs', async () => {
    const t1 = {
      ...withUrls,
      role: 't1',
      file_name: 'before.jpg',
      urls: { ...withUrls.urls, overlay: '/t1.jpg' },
    }
    const t2 = {
      ...withUrls,
      role: 't2',
      file_name: 'after.jpg',
      urls: { ...withUrls.urls, overlay: '/t2.jpg' },
    }
    serve({
      '/analyses/a1': { analysis: analysis({ mode: 'paired', images: [t1, t2] }) },
      '/classes': { classes },
      '/model': { test_metrics: null },
    })
    renderAt('/analyses/a1/segmentation')
    expect(await screen.findByRole('img', { name: /after.jpg/ })).toHaveAttribute('src', '/t2.jpg')
    fireEvent.click(screen.getByRole('radio', { name: 'T1' }))
    expect(screen.getByRole('img', { name: /before.jpg/ })).toHaveAttribute('src', '/t1.jpg')
  })
})

describe('temporal change view (M7)', () => {
  const pairImage = (role, date) => ({
    ...image,
    role,
    file_name: `${role}.jpg`,
    capture_date: date,
    urls: { overlay: `/${role}-o.jpg`, preprocessed: `/${role}-p.jpg`, aligned: `/${role}-a.jpg` },
  })
  const legend = [
    { key: 'stable', name: 'Stable', color: '#64748b' },
    { key: 'degraded', name: 'Degraded', color: '#e74c3c' },
    { key: 'recovered', name: 'Recovered', color: '#2ecc71' },
    { key: 'new_growth', name: 'New growth', color: '#3498db' },
  ]
  const keys = ['live_coral', 'bleached_coral', 'dead_coral', 'algae', 'substrate', 'others']
  const change = {
    heatmap_url: '/api/analyses/a1/change-map',
    legend,
    area_percent: { stable: 80, degraded: 12.5, recovered: 3, new_growth: 4.5 },
    change_rate: 20,
    net_change: -9.5,
    direction: 'decline',
    main_transitions: [
      {
        from: 'live_coral',
        to: 'bleached_coral',
        from_name: 'Live coral',
        to_name: 'Bleached coral',
        percent: 10.2,
      },
    ],
    transition_matrix: { classes: keys, percent: keys.map(() => keys.map(() => 1)) },
    compared_area_percent: 92,
    alignment: { inliers: 300, inlier_ratio: 0.6, overlap: 0.92 },
  }
  const pair = analysis({
    mode: 'paired',
    model_name: 'baseline_mitb2_unetpp (epoch 59)',
    images: [pairImage('t1', '2024-01-10'), pairImage('t2', '2025-01-10')],
    arhs: { score: 55, category: 'moderate' },
    previous: null,
    change,
  })

  it('shows images, heatmap, area cards, change rate, transitions and ARHS', async () => {
    serve({ '/analyses/a1': { analysis: pair }, '/classes': { classes: [] }, '/model': {} })
    renderAt('/analyses/a1')
    expect(await screen.findByText('T1 and T2 side by side')).toBeInTheDocument()
    expect(screen.getByRole('img', { name: /T2 – later/ })).toHaveAttribute('src', '/t2-a.jpg')
    expect(screen.getByRole('img', { name: /Change heatmap/ })).toHaveAttribute(
      'src',
      '/api/analyses/a1/change-map',
    )
    expect(screen.getByText('12.5%')).toBeInTheDocument() // degraded card (FR7.3)
    expect(screen.getByText('20.0%')).toBeInTheDocument() // change rate (FR7.4)
    expect(screen.getByText(/Net decline/)).toHaveTextContent('-9.5%')
    expect(screen.getByText('10.2%')).toBeInTheDocument() // main transition (FR7.5)
    expect(screen.getByRole('img', { name: 'ARHS 55 out of 100, Moderate' })).toBeInTheDocument()
    expect(screen.getByText(/92% of the scene/)).toBeInTheDocument()
    expect(screen.getByText(/not been evaluated yet/)).toBeInTheDocument()
    expect(screen.queryByText(/placeholder model/)).not.toBeInTheDocument()
    fireEvent.click(screen.getByLabelText('Show segmentation'))
    expect(screen.getByRole('img', { name: /T2 – later/ })).toHaveAttribute('src', '/t2-o.jpg')
  })

  it('labels change metrics by the type of pairs (FR7.7)', async () => {
    serve({
      '/analyses/a1': { analysis: pair },
      '/classes': { classes: [] },
      '/model': {
        change_metrics: {
          synthetic: { label: 'Synthetic', pairs: 300, change_accuracy: 0.93, kappa: 0.71 },
        },
      },
    })
    renderAt('/analyses/a1')
    expect(await screen.findByText(/Synthetic pairs · 300 pairs/)).toBeInTheDocument()
    expect(screen.getByText('0.93')).toBeInTheDocument()
    expect(screen.getByText('0.71')).toBeInTheDocument()
  })
})
