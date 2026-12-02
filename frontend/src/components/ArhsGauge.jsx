/* ARHS 0–100 half-circle gauge (FR6.2) with traffic-light bands and a text label (FR6.3, USE-8). */

const BANDS = [
  { from: 0, to: 40, color: '#ef4444' }, // Critical 0–39
  { from: 40, to: 70, color: '#f59e0b' }, // Moderate 40–69
  { from: 70, to: 100, color: '#10b981' }, // Healthy 70–100
]
const LABEL = { healthy: 'Healthy', moderate: 'Moderate', critical: 'Critical' }
const TEXT = { healthy: 'text-emerald-300', moderate: 'text-amber-300', critical: 'text-red-300' }

const R = 80
const CX = 100
const CY = 100

function point(value, radius = R) {
  const angle = Math.PI * (1 - value / 100) // 0 → left, 100 → right
  return [CX + radius * Math.cos(angle), CY - radius * Math.sin(angle)]
}

function arc(from, to) {
  const [x1, y1] = point(from)
  const [x2, y2] = point(to)
  return `M ${x1} ${y1} A ${R} ${R} 0 0 1 ${x2} ${y2}`
}

export default function ArhsGauge({ score, category }) {
  const [nx, ny] = point(score, R - 18)
  return (
    <figure className="flex flex-col items-center">
      <svg
        viewBox="0 0 200 120"
        className="w-full max-w-xs"
        role="img"
        aria-label={`ARHS ${score} out of 100, ${LABEL[category]}`}
      >
        {BANDS.map((b) => (
          <path
            key={b.from}
            d={arc(b.from, b.to)}
            stroke={b.color}
            strokeWidth="14"
            fill="none"
            opacity="0.85"
          />
        ))}
        <line
          x1={CX}
          y1={CY}
          x2={nx}
          y2={ny}
          stroke="#e2e8f0"
          strokeWidth="3"
          strokeLinecap="round"
        />
        <circle cx={CX} cy={CY} r="5" fill="#e2e8f0" />
        <text x="18" y="116" fontSize="9" fill="#94a3b8">
          0
        </text>
        <text x="174" y="116" fontSize="9" fill="#94a3b8">
          100
        </text>
      </svg>
      <figcaption className="-mt-2 text-center">
        <span className="block text-5xl font-bold text-slate-100">{score}</span>
        <span className={`mt-1 block text-lg font-semibold ${TEXT[category]}`}>
          {LABEL[category]}
        </span>
      </figcaption>
    </figure>
  )
}
