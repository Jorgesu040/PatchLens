import { useEffect } from 'react'
import { Trash2 } from 'lucide-react'
import { ANALYSIS_STATUS } from '../constants/analysisStatus.js'
import { formatDate } from '../utils/format.js'
import PageHeader from '../components/layout/PageHeader.jsx'
import Button from '../components/ui/Button.jsx'
import Panel from '../components/ui/Panel.jsx'
import StateMessage from '../components/ui/StateMessage.jsx'
import Tag from '../components/ui/Tag.jsx'

function AnalysisRow({ analysis, onOpen, onDelete }) {
  const status = ANALYSIS_STATUS[analysis.status] ?? ANALYSIS_STATUS.error

  return (
    <li className="grid items-center gap-3 border-t border-border py-4 first:border-t-0 md:grid-cols-[minmax(0,1fr)_auto_auto_auto]">
      <div className="min-w-0">
        <h3 className="font-semibold break-all">{analysis.name}</h3>
        <p className="text-xs text-muted">{formatDate(analysis.createdAt)}</p>
      </div>
      <Tag status={status.tag}>{status.label}</Tag>
      <Button onClick={() => onOpen(analysis)}>Abrir análisis</Button>
      <button
        type="button"
        onClick={() => onDelete(analysis)}
        aria-label={`Eliminar análisis ${analysis.name}`}
        title="Eliminar análisis"
        className="inline-flex size-11 items-center justify-center rounded-xs border border-border bg-raised text-muted hover:border-delete hover:bg-delete-bg hover:text-delete"
      >
        <Trash2 className="size-4" aria-hidden="true" />
      </button>
    </li>
  )
}

/** Lista todos los análisis guardados en el backend y permite abrirlos o eliminarlos. */
export default function SavedAnalysesView({ analyses, loading, error, onRefresh, onOpen, onNew, onDelete }) {
  useEffect(() => {
    onRefresh()
  }, [onRefresh])

  return (
    <section>
      <PageHeader
        eyebrow="Historial"
        title="Análisis guardados"
        intro="Abre un análisis para consultar su informe, sus trazas o continuar la conversación."
        aside={<Button onClick={onNew}>Nuevo análisis</Button>}
      />

      <Panel>
        {analyses.length > 0 && (
          <ul className={loading || error ? 'mb-5' : ''}>
            {analyses.map((analysis) => (
              <AnalysisRow key={analysis.id} analysis={analysis} onOpen={onOpen} onDelete={onDelete} />
            ))}
          </ul>
        )}

        {loading && !analyses.length && <StateMessage kind="loading" title="Cargando análisis del servidor…" />}
        {error && (
          <StateMessage kind="error" title="No se pudieron cargar los análisis del servidor">
            {error.message}
          </StateMessage>
        )}
        {!loading && !error && !analyses.length && (
          <StateMessage kind="empty" title="Todavía no hay análisis guardados">
            Inicia un nuevo análisis para comparar dos versiones.
          </StateMessage>
        )}
      </Panel>
    </section>
  )
}
