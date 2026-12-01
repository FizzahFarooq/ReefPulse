/* Small shared UI building blocks (one visual theme, UI-1). */

export function TextField({ label, error, id, hint, ...inputProps }) {
  const errorId = `${id}-error`
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium text-slate-200">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={error ? 'true' : 'false'}
        aria-describedby={error ? errorId : undefined}
        className={`block w-full rounded-lg border bg-slate-950 px-3 py-2 text-slate-100 shadow-sm outline-none focus:ring-2 disabled:bg-slate-800 disabled:text-slate-400 ${
          error
            ? 'border-red-500 focus:ring-red-500/30'
            : 'border-slate-700 focus:border-teal-400 focus:ring-teal-400/30'
        }`}
        {...inputProps}
      />
      {hint && !error && <p className="text-xs text-slate-400">{hint}</p>}
      {error && (
        <p id={errorId} role="alert" className="text-sm text-red-400">
          {error}
        </p>
      )}
    </div>
  )
}

export function Button({ variant = 'primary', loading, children, className = '', ...props }) {
  const styles = {
    primary: 'bg-teal-400 text-slate-950 hover:bg-teal-300 focus:ring-teal-400/40',
    danger: 'bg-red-600 text-white hover:bg-red-500 focus:ring-red-500/40',
    secondary:
      'border border-slate-700 bg-slate-900 text-slate-200 hover:bg-slate-800 focus:ring-slate-200',
  }
  return (
    <button
      className={`inline-flex items-center justify-center rounded-lg px-4 py-2 text-sm font-semibold shadow-sm outline-none focus:ring-2 disabled:cursor-not-allowed disabled:opacity-60 ${styles[variant]} ${className}`}
      disabled={loading || props.disabled}
      {...props}
    >
      {loading ? 'Please wait…' : children}
    </button>
  )
}

export function Alert({ kind = 'error', children }) {
  if (!children) return null
  const styles = {
    error: 'border-red-500/40 bg-red-500/10 text-red-200',
    success: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200',
    info: 'border-sky-500/40 bg-sky-500/10 text-sky-200',
  }
  return (
    <div
      role={kind === 'error' ? 'alert' : 'status'}
      className={`rounded-lg border px-3 py-2 text-sm ${styles[kind]}`}
    >
      {children}
    </div>
  )
}

export function FullPageMessage({ children }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-950 text-slate-300">
      {children}
    </div>
  )
}

export function Logo({ className = '' }) {
  return (
    <span className={`font-bold tracking-tight text-teal-300 ${className}`}>
      Reef<span className="text-sky-400">Pulse</span>
    </span>
  )
}

/** Copyright line shown on every screen (UI-10). */
export function Footer() {
  return (
    <footer className="py-6 text-center text-xs text-slate-400">
      © {new Date().getFullYear()} ReefPulse. All rights reserved.
    </footer>
  )
}
