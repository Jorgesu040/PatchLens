import { useEffect } from 'react'
import { getTraces } from '../api/analyses.js'
import { POLL_INTERVAL_MS } from '../constants/stages.js'

/**
 * Consulta periódicamente `GET /api/analyses/{id}/traces` mientras el análisis `id`
 * está en ejecución (`status === 'running'`) y actualiza `stage`, `status` y `logs`.
 */
export default function useAnalysisPolling(id, update) {
  useEffect(() => {
    if (!id) return
    let cancelled = false

    async function poll() {
      const traces = await getTraces(id)
      if (cancelled) return
      update(id, (analysis) => ({
        ...analysis,
        stage: traces.stage,
        status: traces.status,
        endedAt: traces.status !== 'running' ? Date.now() : analysis.endedAt,
        logs: traces.logs,
        messages: traces.messages?.length ? traces.messages : analysis.messages,
      }))
    }

    const timer = setInterval(poll, POLL_INTERVAL_MS)
    return () => {
      cancelled = true
      clearInterval(timer)
    }
  }, [id, update])
}
