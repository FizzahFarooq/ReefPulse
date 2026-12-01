/* Small shared UI building blocks (one visual theme, UI-1). */

export function TextField({ label, error, id, hint, ...inputProps }) {
  const errorId = `${id}-error`
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium text-slate-700">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={error ? 'true' : 'false'}
        aria-describedby={error ? errorId : undefined}
        className={`block w-full rounded-lg border px-3 py-2 text-slate-900 shadow-sm outline-none focus:ring-2 disabled:bg-slate-100 disabled:text-slate-500 ${
          error
            ? 'border-red-400 focus:ring-red-200'
            : 'border-slate-300 focus:border-teal-500 focus:ring-teal-100'
        }`}
        {...inputProps}
      />
      {hint && !error && <p className="text-xs text-slate-500">{hint}</p>}
      {error && (
        <p id={errorId} role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
    </div>
  )
}

export function Button({ variant = 'primary', loading, children, className = '', ...props }) {
  const styles = {
    primary: 'bg-teal-600 text-white hover:bg-teal-700 focus:ring-teal-200',
    danger: 'bg-red-600 text-white hover:bg-red-700 focus:ring-red-200',
    secondary:
      'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 focus:ring-slate-200',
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
    error: 'border-red-200 bg-red-50 text-red-800',
    success: 'border-green-200 bg-green-50 text-green-800',
    info: 'border-sky-200 bg-sky-50 text-sky-800',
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
    <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-600">
      {children}
    </div>
  )
}

export function Logo({ className = '' }) {
  return (
    <span className={`font-bold tracking-tight text-teal-700 ${className}`}>
      Reef<span className="text-sky-600">Pulse</span>
    </span>
  )
}
