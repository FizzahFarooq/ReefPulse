import { useEffect, useRef, useState } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router'
import { Footer, Logo } from '../components/ui'
import { useLogout, useMe } from '../auth/useAuth'

const tabClass = ({ isActive }) =>
  `rounded-md px-3 py-2 text-sm font-medium ${
    isActive ? 'bg-teal-400/15 text-teal-300' : 'text-slate-300 hover:bg-slate-800 hover:text-white'
  }`

/** Shell for every authenticated screen: navigation bar + profile menu (FR5.1, FR4.4). */
export default function AppLayout() {
  const { data: user } = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  const [menuOpen, setMenuOpen] = useState(false)
  const menuRef = useRef(null)

  useEffect(() => {
    const close = (e) =>
      menuRef.current && !menuRef.current.contains(e.target) && setMenuOpen(false)
    document.addEventListener('mousedown', close)
    return () => document.removeEventListener('mousedown', close)
  }, [])

  const handleLogout = () =>
    logout.mutate(undefined, {
      onSettled: () =>
        navigate('/login', { replace: true, state: { message: 'You have been logged out.' } }),
    })

  const initials = (user?.full_name ?? '?')
    .split(' ')
    .map((p) => p[0])
    .slice(0, 2)
    .join('')
    .toUpperCase()

  return (
    <div className="flex min-h-screen flex-col bg-slate-950">
      <header className="border-b border-slate-800 bg-slate-900/80 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center gap-6 px-4">
          <Link to="/dashboard">
            <Logo className="text-xl" />
          </Link>
          <nav className="flex gap-1" aria-label="Main">
            <NavLink to="/dashboard" className={tabClass}>
              Dashboard
            </NavLink>
            <NavLink to="/analysis" className={tabClass}>
              Analysis
            </NavLink>
          </nav>
          <div className="relative ml-auto" ref={menuRef}>
            <button
              type="button"
              onClick={() => setMenuOpen((o) => !o)}
              aria-haspopup="menu"
              aria-expanded={menuOpen}
              className="flex items-center gap-2 rounded-full py-1 pr-2 pl-1 hover:bg-slate-800"
            >
              <span className="flex h-8 w-8 items-center justify-center rounded-full bg-teal-400 text-xs font-semibold text-slate-950">
                {initials}
              </span>
              <span className="hidden text-sm text-slate-200 sm:inline">{user?.full_name}</span>
            </button>
            {menuOpen && (
              <div
                role="menu"
                className="absolute right-0 z-10 mt-2 w-48 rounded-lg border border-slate-800 bg-slate-900 py-1 shadow-lg"
              >
                <Link
                  role="menuitem"
                  to="/profile"
                  onClick={() => setMenuOpen(false)}
                  className="block px-4 py-2 text-sm text-slate-200 hover:bg-slate-800"
                >
                  Profile &amp; settings
                </Link>
                <button
                  role="menuitem"
                  type="button"
                  onClick={handleLogout}
                  className="block w-full px-4 py-2 text-left text-sm text-slate-200 hover:bg-slate-800"
                >
                  Log Out
                </button>
              </div>
            )}
          </div>
        </div>
      </header>
      <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">
        <Outlet />
      </main>
      <Footer />
    </div>
  )
}
