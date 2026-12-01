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
  it('shows coverage for a completed analysis', async () => {
    serve({ '/analyses/a1': { analysis: analysis() } })
    renderAt('/analyses/a1')
    expect(await screen.findByText('Class coverage')).toBeInTheDocument()
    expect(screen.getByText('Live coral')).toBeInTheDocument()
    expect(screen.getByText('40.0%')).toBeInTheDocument()
    expect(screen.getByText(/placeholder model/)).toBeInTheDocument()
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
