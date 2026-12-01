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

const user = {
  id: 1,
  full_name: 'Eman Mansoor',
  email: 'eman@example.com',
  organization: 'Reef Lab',
}
const httpError = (status, data) => Object.assign(new Error('http'), { response: { status, data } })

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

const type = (label, value) => fireEvent.input(screen.getByLabelText(label), { target: { value } })

beforeEach(() => {
  vi.resetAllMocks()
  api.get.mockRejectedValue(httpError(401, { message: 'Please log in to continue.' })) // logged out
})

describe('route guards', () => {
  it('sends a guest from a protected page to the login page', async () => {
    renderAt('/profile')
    expect(await screen.findByRole('heading', { name: 'Log in' })).toBeInTheDocument()
  })

  it('shows the dashboard to a logged-in user', async () => {
    api.get.mockImplementation((url) =>
      Promise.resolve({
        data:
          url === '/auth/me'
            ? { user }
            : url === '/locations'
              ? { locations: [] }
              : { analyses: [], total: 0 },
      }),
    )
    renderAt('/login')
    expect(await screen.findByRole('heading', { name: 'Analyze reef images' })).toBeInTheDocument()
  })
})

describe('registration (M1)', () => {
  it('shows an error beside each invalid field', async () => {
    renderAt('/register')
    await screen.findByRole('button', { name: 'Register' })
    type('Email', 'not-an-email')
    type('Password', 'short')
    fireEvent.click(screen.getByRole('button', { name: 'Register' }))
    expect(await screen.findByText('Full name is required.')).toBeInTheDocument()
    expect(screen.getByText('Organization is required.')).toBeInTheDocument()
    expect(screen.getByText(/valid email address/)).toBeInTheDocument()
    expect(
      screen.getByText(/at least 8 characters and contain letters and numbers/, {
        selector: '[role=alert]',
      }),
    ).toBeInTheDocument()
    expect(api.post).not.toHaveBeenCalled()
  })

  it('shows a server error beside the field and keeps non-password input', async () => {
    api.post.mockRejectedValue(
      httpError(400, { errors: { email: ['An account with this email already exists.'] } }),
    )
    renderAt('/register')
    await screen.findByRole('button', { name: 'Register' })
    type('Full name', 'Eman Mansoor')
    type('Email', 'eman@example.com')
    type('Organization', 'Reef Lab')
    type('Password', 'coral1234')
    type('Confirm password', 'coral1234')
    fireEvent.click(screen.getByRole('button', { name: 'Register' }))
    expect(
      await screen.findByText('An account with this email already exists.'),
    ).toBeInTheDocument()
    expect(screen.getByLabelText('Full name')).toHaveValue('Eman Mansoor')
    expect(screen.getByLabelText('Password')).toHaveValue('')
  })

  it('goes to the login page with a confirmation after success', async () => {
    api.post.mockResolvedValue({ data: {} })
    renderAt('/register')
    await screen.findByRole('button', { name: 'Register' })
    type('Full name', 'Eman Mansoor')
    type('Email', 'eman@example.com')
    type('Organization', 'Reef Lab')
    type('Password', 'coral1234')
    type('Confirm password', 'coral1234')
    fireEvent.click(screen.getByRole('button', { name: 'Register' }))
    expect(await screen.findByText('Account created. You can now log in.')).toBeInTheDocument()
  })
})

describe('login (M2)', () => {
  it('shows one generic message and clears only the password', async () => {
    api.post.mockRejectedValue(httpError(401, { message: 'Incorrect email or password.' }))
    renderAt('/login')
    await screen.findByRole('button', { name: 'Log In' })
    type('Email', 'eman@example.com')
    type('Password', 'wrong1234')
    fireEvent.click(screen.getByRole('button', { name: 'Log In' }))
    expect(await screen.findByText('Incorrect email or password.')).toBeInTheDocument()
    expect(screen.getByLabelText('Email')).toHaveValue('eman@example.com')
    await waitFor(() => expect(screen.getByLabelText('Password')).toHaveValue(''))
  })
})

describe('password reset (M3)', () => {
  it('explains an invalid link and offers a new one', async () => {
    renderAt('/reset-password')
    expect(await screen.findByText(/invalid, has expired or was already used/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Request a new link' })).toBeInTheDocument()
  })
})
