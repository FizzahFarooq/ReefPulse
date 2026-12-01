import { Navigate, Outlet, useLocation } from 'react-router'
import { useMe } from './useAuth'
import { FullPageMessage } from '../components/ui'

/** Pages M4-M10: only for logged-in users; others go to the login page (FR2.3). */
export function RequireAuth() {
  const { data: user, isPending, isError } = useMe()
  const location = useLocation()
  if (isPending) return <FullPageMessage>Loading…</FullPageMessage>
  if (isError)
    return <FullPageMessage>Cannot reach the server. Please try again later.</FullPageMessage>
  if (!user) return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <Outlet />
}

/** Login / register / recovery: a logged-in user is sent to the dashboard instead. */
export function GuestOnly() {
  const { data: user, isPending } = useMe()
  if (isPending) return <FullPageMessage>Loading…</FullPageMessage>
  if (user) return <Navigate to="/dashboard" replace />
  return <Outlet />
}
