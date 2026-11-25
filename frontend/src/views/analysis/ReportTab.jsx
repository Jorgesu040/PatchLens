import { getReport } from '../../api/analyses.js'
import useFetch from '../../hooks/useFetch.js'
import AssessmentMetrics from '../../components/ui/AssessmentMetrics.jsx'
import MarkdownContent from '../../components/ui/MarkdownContent.jsx'
import StateMessage from '../../components/ui/StateMessage.jsx'

/** Informe del análisis en Markdown generado por el agente. */
export default function ReportTab({ analysis }) {
  const { data, error, loading } = useFetch((signal) => getReport(analysis.id, signal), [analysis.id])

  if (loading) return <StateMessage kind="loading" title="Cargando informe…" />
  if (error) {
    return (
      <StateMessage kind="error" title="No se pudo cargar el informe">
        {error.message}
      </StateMessage>
    )
  }
  if (!data?.content) {
    return (
      <StateMessage kind="empty" title="Informe vacío">
        No se ha generado un informe para este análisis.
      </StateMessage>
    )
  }

  return (
    <div className="grid min-w-0 gap-5">
      <AssessmentMetrics metrics={data.metrics} />
      <div className="min-w-0 rounded-xs border border-border bg-ink p-5 text-sm">
        <MarkdownContent>{data.content}</MarkdownContent>
      </div>
    </div>
  )
}
