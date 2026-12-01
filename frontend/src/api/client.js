import axios from 'axios'

// Session cookie auth: the browser sends the httpOnly cookie automatically.
export const api = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL || '/api',
  withCredentials: true,
  headers: { 'Content-Type': 'application/json' },
})

let onSessionExpired = () => {}

/** Called by the auth layer so a 401 anywhere logs the UI out (SEC-5 idle timeout). */
export function setSessionExpiredHandler(fn) {
  onSessionExpired = fn
}

api.interceptors.response.use(
  (response) => response,
  (error) => {
    const url = error.config?.url ?? ''
    if (error.response?.status === 401 && !url.startsWith('/auth/')) onSessionExpired()
    return Promise.reject(error)
  },
)

/** Human-readable message for any failed request. */
export function errorMessage(error) {
  if (!error.response) return 'Cannot reach the server. Check your connection and try again.'
  return error.response.data?.message ?? 'Something went wrong. Please try again.'
}

/** Copy the API's per-field errors ({errors: {field: [msg]}}) into react-hook-form. */
export function applyFieldErrors(error, setError) {
  const errors = error.response?.data?.errors
  if (!errors) return false
  Object.entries(errors).forEach(([field, messages]) =>
    setError(field, { type: 'server', message: [].concat(messages)[0] }),
  )
  return true
}
