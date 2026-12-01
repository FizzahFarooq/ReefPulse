import { useMe } from '../auth/useAuth'

function Placeholder({ title, children }) {
  return (
    <div className="rounded-2xl border border-dashed border-slate-300 bg-white p-10 text-center">
      <h1 className="text-2xl font-semibold text-slate-900">{title}</h1>
      <p className="mt-2 text-slate-500">{children}</p>
    </div>
  )
}

/** M5 – built in Phase 2. */
export function DashboardPage() {
  const { data: user } = useMe()
  return (
    <Placeholder title={`Welcome, ${user.full_name.split(' ')[0]}`}>
      Image upload and recent analyses arrive here in Phase 2.
    </Placeholder>
  )
}

/** M9 – built in Phase 5. */
export function AnalysisPage() {
  return (
    <Placeholder title="ARHS trend analytics">
      Trends per location arrive here in Phase 5.
    </Placeholder>
  )
}
