import { Footer, Logo } from '../components/ui'

/** Centered card used by the guest pages (M1-M3). */
export default function AuthLayout({ title, subtitle, children, footer }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-950 via-slate-900 to-teal-950 px-4 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <Logo className="text-3xl" />
          <p className="mt-1 text-sm text-slate-400">Automated coral reef health assessment</p>
        </div>
        <main className="rounded-2xl border border-slate-800 bg-slate-900 p-8 shadow-sm">
          <h1 className="text-xl font-semibold text-slate-100">{title}</h1>
          {subtitle && <p className="mt-1 text-sm text-slate-400">{subtitle}</p>}
          <div className="mt-6">{children}</div>
        </main>
        {footer && <div className="mt-4 text-center text-sm text-slate-300">{footer}</div>}
        <Footer />
      </div>
    </div>
  )
}
