import { useState } from 'react'
import { getReport } from '../../api/analyses.js'
import useFetch from '../../hooks/useFetch.js'
import StateMessage from '../../components/ui/StateMessage.jsx'
import Tag from '../../components/ui/Tag.jsx'

const VARIANT_META = {
  old: { badge: '01 / ANTES', title: 'Versión anterior' },
  new: { badge: '02 / DESPUÉS', title: 'Versión nueva' },
}

const STATUS_TAG = {
  completed: { status: 'added', label: 'Completado' },
  timeout: { status: 'modified', label: 'Timeout' },
  error: { status: 'error', label: 'Error' },
}

function OutputBlock({ title, content, emptyText = '(vacío)', tone = 'text-fg' }) {
  return (
    <div className="min-w-0">
      <p className="mb-1.5 font-mono text-[11px] font-semibold tracking-[.08em] text-muted uppercase">{title}</p>
      <pre className={`max-h-56 max-w-full overflow-auto rounded-xs border border-border bg-surface p-3 font-mono text-xs whitespace-pre-wrap break-words ${content ? tone : 'text-muted italic'}`}>
        {content || emptyText}
      </pre>
    </div>
  )
}

function VariantCard({ variant, result, fileName }) {
  const meta = VARIANT_META[variant]
  const statusInfo = STATUS_TAG[result?.status] ?? { status: 'error', label: result?.status ?? 'Desconocido' }
  const traceText = result?.trace ?? ''
  const traceLineCount = traceText ? traceText.split(/\r?\n/).filter(Boolean).length : 0

  return (
    <div className="grid min-w-0 content-start gap-4 rounded-xs border border-border bg-ink p-4">
      <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border pb-3">
        <div className="min-w-0">
          <p className="font-mono text-[11px] tracking-[.08em] text-muted uppercase">{meta.badge}</p>
          <h3 className="truncate text-sm font-semibold text-fg">
            {meta.title}
            {fileName && <span className="ml-2 font-mono text-xs font-normal text-muted">{fileName}</span>}
          </h3>
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {result?.exit_code !== null && result?.exit_code !== undefined && (
            <span className="rounded-xs border border-border bg-surface px-2 py-1 font-mono text-[11px] text-fg">
              exit {result.exit_code}
            </span>
          )}
          <Tag status={statusInfo.status}>{statusInfo.label}</Tag>
        </div>
      </div>

      {result?.error && (
        <StateMessage kind="error" title="Error en la ejecución dinámica">
          {result.error}
        </StateMessage>
      )}

      <div className="grid min-w-0 gap-4 md:grid-cols-2">
        <OutputBlock title="stdout" content={result?.stdout} />
        <OutputBlock title="stderr" content={result?.stderr} tone="text-delete" />
      </div>

      <details className="group min-w-0 overflow-hidden rounded-xs border border-border bg-surface font-mono text-xs">
        <summary className="flex cursor-pointer list-none items-center justify-between gap-2 p-3 hover:bg-raised [&::-webkit-details-marker]:hidden">
          <span className="font-semibold tracking-[.08em] text-accent uppercase">Traza strace</span>
          <span className="shrink-0 text-muted">
            {traceLineCount} líneas{' '}
            <span aria-hidden="true" className="inline-block group-open:rotate-180">
              ▾
            </span>
          </span>
        </summary>
        <pre className="max-h-96 max-w-full overflow-auto border-t border-border p-3 text-[11px] leading-relaxed whitespace-pre text-fg">
          {traceText || '(sin traza registrada)'}
        </pre>
      </details>

      {result?.disk_path && (
        <p className="truncate font-mono text-[11px] text-muted" title={result.disk_path}>
          Disco conservado: <span className="text-fg">{result.disk_path}</span>
        </p>
      )}
    </div>
  )
}

/** Resultados de la ejecución dinámica en QEMU (stdout, stderr, exit_code y traza strace). */
export default function DynamicTab({ analysis }) {
  const { data, error, loading } = useFetch((signal) => getReport(analysis.id, signal), [analysis.id])
  const [selectedRun, setSelectedRun] = useState('')

  if (loading) return <StateMessage kind="loading" title="Cargando resultados dinámicos…" />
  if (error) {
    return (
      <StateMessage kind="error" title="No se pudieron cargar los resultados dinámicos">
        {error.message}
      </StateMessage>
    )
  }

  const cfg = analysis.config?.dynamicAnalysis
  const runs = [
    ...(data?.dynamicAnalysis
      ? [{ id: 'initial', label: 'Ejecución inicial', ...data.dynamicAnalysis, scenario: cfg?.scenario, allow_internet_access: cfg?.allow_internet_access }]
      : []),
    ...Object.entries(data?.dynamicRuns ?? {}).map(([id, run]) => ({
      id,
      label: `Agente (${id})`,
      ...run,
      allow_internet_access: run.scenario?.allow_internet_access,
    })),
  ]

  if (!runs.length) {
    return (
      <StateMessage kind="empty" title="Sin resultados dinámicos">
        No se registró ninguna captura dinámica con QEMU en este análisis.
      </StateMessage>
    )
  }

  const active = runs.find((run) => run.id === selectedRun) ?? runs[0]
  const scenario = active.scenario ?? {}

  return (
    <div className="grid min-w-0 gap-5">
      {runs.length > 1 && (
        <label className="flex max-w-xs flex-col gap-1.5 text-xs">
          <span className="font-semibold text-fg">Ejecución dinámica</span>
          <select
            value={active.id}
            onChange={(event) => setSelectedRun(event.target.value)}
            className="h-10 rounded-xs border border-border bg-ink px-2.5 font-mono text-xs text-fg focus:border-action"
          >
            {runs.map((run) => (
              <option key={run.id} value={run.id}>
                {run.label}
              </option>
            ))}
          </select>
        </label>
      )}

      <div className="flex flex-wrap gap-x-5 gap-y-1 rounded-xs border border-border bg-ink px-4 py-3 text-xs text-muted">
        <span>
          Timeout VM: <strong className="font-mono text-fg">{scenario.timeout ?? 60} s</strong>
        </span>
        <span>
          Internet: <strong className="text-fg">{active.allow_internet_access ? 'Permitido' : 'Aislada'}</strong>
        </span>
        <span>
          Discos: <strong className="text-fg">{cfg?.keep_disk ? 'Conservados' : 'Descartados'}</strong>
        </span>
        {scenario.prepare && (
          <span>
            Preparación: <code className="font-mono text-fg">{scenario.prepare}</code>
          </span>
        )}
        {Array.isArray(scenario.args) && scenario.args.length > 0 && (
          <span>
            Args: <code className="font-mono text-fg">{scenario.args.join(' ')}</code>
          </span>
        )}
      </div>

      <div className="grid min-w-0 gap-4">
        <VariantCard variant="old" result={active.old} fileName={analysis.config?.oldFile?.name} />
        <VariantCard variant="new" result={active.new} fileName={analysis.config?.newFile?.name} />
      </div>
    </div>
  )
}
