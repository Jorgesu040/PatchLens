import { useState } from 'react'
import { CircularProgressbar, buildStyles } from 'react-circular-progressbar'
import 'react-circular-progressbar/dist/styles.css'

const TONE_COLORS = {
  safe: '#84d9b1',
  info: '#b9beff',
  warning: '#ffdb5a',
  danger: '#ff9688',
  neutral: '#697081',
}

/** Tarjetas interactivas de valoración 0-100 con anillo circular y detalle inferior. */
export default function AssessmentMetrics({ metrics }) {
  const [selectedId, setSelectedId] = useState(metrics[0]?.id ?? null)

  if (!metrics?.length) return null

  const selected = metrics.find((metric) => metric.id === selectedId) ?? metrics[0]

  return (
    <section
      aria-label="Valoración general del cambio"
      className="grid gap-5 rounded-xs border border-border bg-ink p-5"
    >
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-[repeat(auto-fit,minmax(11rem,1fr))]">
        {metrics.map((metric) => {
          const active = metric.id === selected.id
          const hasScore = typeof metric.score === 'number'
          const pathColor = hasScore ? (TONE_COLORS[metric.tone] ?? TONE_COLORS.info) : TONE_COLORS.neutral

          return (
            <button
              key={metric.id}
              type="button"
              aria-pressed={active}
              onClick={() => setSelectedId(metric.id)}
              className={`flex flex-col items-center rounded-sm border px-4 py-5 text-center transition-colors ${
                active
                  ? 'border-accent/70 bg-selection/45'
                  : 'border-border/50 bg-surface/60 hover:border-border hover:bg-raised/60'
              }`}
            >
              <div className="size-16">
                <CircularProgressbar
                  value={hasScore ? metric.score : 0}
                  text={hasScore ? String(metric.score) : '—'}
                  strokeWidth={10}
                  styles={buildStyles({
                    strokeLinecap: 'butt',
                    pathColor,
                    trailColor: '#2c3244',
                    textColor: '#f3f4ea',
                    textSize: '28px',
                    pathTransitionDuration: 0.35,
                  })}
                />
              </div>
              <span className="mt-3 text-sm font-semibold text-fg">{metric.label}</span>
              <span className="mt-1 text-xs text-muted">
                {hasScore ? `${metric.level} · ${metric.score}/100` : metric.level}
              </span>
            </button>
          )
        })}
      </div>

      <div className="border-t border-border/50 pt-4">
        <h3 className="text-base font-semibold text-fg">{selected.headline}</h3>
        <p className="mt-1.5 text-sm leading-relaxed text-fg/90">{selected.summary}</p>
        {selected.evidence && (
          <p className="mt-2 font-mono text-xs text-muted">{selected.evidence}</p>
        )}
      </div>
    </section>
  )
}
