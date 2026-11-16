import { useCallback, useEffect, useState } from 'react'
import { deleteAnalysis, listAnalyses } from './api/analyses.js'
import useAnalysisPolling from './hooks/useAnalysisPolling.js'
import Navbar from './components/layout/Navbar.jsx'
import ConfirmModal from './components/ui/ConfirmModal.jsx'
import CredentialsView from './views/CredentialsView.jsx'
import NewAnalysisView from './views/NewAnalysisView.jsx'
import SavedAnalysesView from './views/SavedAnalysesView.jsx'
import AnalysisView from './views/analysis/AnalysisView.jsx'

export default function App() {
  const [view, setView] = useState('new')
  const [analyses, setAnalyses] = useState([])
  const [loadingAnalyses, setLoadingAnalyses] = useState(true)
  const [analysesError, setAnalysesError] = useState(null)
  const [openId, setOpenId] = useState(null)
  const [pendingDelete, setPendingDelete] = useState(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState(null)

  const openAnalysis = analyses.find((analysis) => analysis.id === openId)
  const runningId = analyses.find((analysis) => analysis.status === 'running')?.id

  const updateAnalysis = useCallback((id, updater) => {
    setAnalyses((list) => list.map((analysis) => (analysis.id === id ? updater(analysis) : analysis)))
  }, [])

  const refreshAnalyses = useCallback(async () => {
    try {
      const items = await listAnalyses()
      setAnalyses((list) => {
        const byId = new Map(list.map((item) => [item.id, item]))
        const synced = items.map((item) => {
          const existing = byId.get(item.id)
          return existing?.status === 'running' ? existing : item
        })
        const runningOnly = list.filter(
          (item) => item.status === 'running' && !items.some((remote) => remote.id === item.id),
        )
        return [...runningOnly, ...synced]
      })
      setAnalysesError(null)
    } catch (error) {
      setAnalysesError(error)
    } finally {
      setLoadingAnalyses(false)
    }
  }, [])

  useEffect(() => {
    refreshAnalyses()
  }, [refreshAnalyses])

  useAnalysisPolling(runningId, updateAnalysis)

  function openById(analysisOrId) {
    if (typeof analysisOrId === 'string') {
      setOpenId(analysisOrId)
    } else {
      setAnalyses((list) =>
        list.some((item) => item.id === analysisOrId.id) ? list : [analysisOrId, ...list],
      )
      setOpenId(analysisOrId.id)
    }
    setView('analysis')
  }

  function startAnalysis(record) {
    setAnalyses((list) => [record, ...list.filter((item) => item.id !== record.id)])
    openById(record.id)
  }

  function cancelAnalysis(id) {
    updateAnalysis(id, (analysis) => ({
      ...analysis,
      status: 'stopped',
      endedAt: Date.now(),
      logs: [...analysis.logs, { at: Date.now(), text: 'Análisis cancelado por el usuario.' }],
    }))
  }

  const cancelDelete = useCallback(() => {
    if (deleting) return
    setPendingDelete(null)
    setDeleteError(null)
  }, [deleting])

  async function confirmDelete() {
    if (!pendingDelete) return
    const targetId = pendingDelete.id
    setDeleting(true)
    setDeleteError(null)
    try {
      await deleteAnalysis(targetId)
      setAnalyses((list) => list.filter((item) => item.id !== targetId))
      if (openId === targetId) {
        setOpenId(null)
        if (view === 'analysis') setView('saved')
      }
      setPendingDelete(null)
    } catch (error) {
      setDeleteError(error.message)
    } finally {
      setDeleting(false)
    }
  }

  return (
    <div className="min-h-screen md:grid md:grid-cols-[16rem_minmax(0,1fr)]">
      <Navbar
        view={view}
        analyses={analyses}
        openAnalysis={openAnalysis}
        onNavigate={setView}
        onOpen={openById}
        onDelete={setPendingDelete}
      />

      <main className="mx-auto w-full max-w-6xl min-w-0 px-5 py-8 md:px-10 md:py-10">
        {view === 'new' && <NewAnalysisView onStart={startAnalysis} />}
        {view === 'saved' && (
          <SavedAnalysesView
            analyses={analyses}
            loading={loadingAnalyses}
            error={analysesError}
            onRefresh={refreshAnalyses}
            onOpen={openById}
            onNew={() => setView('new')}
            onDelete={setPendingDelete}
          />
        )}
        {view === 'credentials' && <CredentialsView />}
        {view === 'analysis' && openAnalysis && (
          <AnalysisView
            key={openAnalysis.id}
            analysis={openAnalysis}
            onUpdate={(updater) => updateAnalysis(openAnalysis.id, updater)}
            onCancel={() => cancelAnalysis(openAnalysis.id)}
          />
        )}
      </main>

      {pendingDelete && (
        <ConfirmModal
          title="Eliminar análisis"
          message={`¿Seguro que quieres eliminar "${pendingDelete.name}"? Se borrarán todos sus archivos del servidor.`}
          confirmLabel="Eliminar"
          busy={deleting}
          error={deleteError}
          onConfirm={confirmDelete}
          onCancel={cancelDelete}
        />
      )}
    </div>
  )
}
