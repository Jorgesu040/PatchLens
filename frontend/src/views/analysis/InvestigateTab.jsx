import { useMemo, useState } from 'react'
import { JSONCrack } from 'jsoncrack-react'
import 'jsoncrack-react/style.css'
import { getJsonFileContent, listJsonFiles } from '../../api/analyses.js'
import useFetch from '../../hooks/useFetch.js'
import { formatSize } from '../../utils/format.js'
import Checkbox from '../../components/ui/Checkbox.jsx'
import StateMessage from '../../components/ui/StateMessage.jsx'

const DEFAULT_MAX_NODES = 1500

/** Recopila rutas de objetos/arrays hasta profundidad 2 para arrancar colapsado sin penalizar el rendimiento. */
function collectInitialCollapsedPaths(value, path = [], depth = 0, out = []) {
  if (!value || typeof value !== 'object' || Array.isArray(value) || depth > 2) return out
  for (const [key, child] of Object.entries(value)) {
    if (!child || typeof child !== 'object') continue
    const nextPath = [...path, key]
    if (depth >= 1 || Array.isArray(child) || Object.keys(child).length > 4) {
      out.push(JSON.stringify(nextPath))
    }
    if (!Array.isArray(child)) {
      collectInitialCollapsedPaths(child, nextPath, depth + 1, out)
    }
  }
  return out
}

/** Explorador visual de los archivos .json generados mediante JSON Crack. */
export default function InvestigateTab({ analysis }) {
  const { data: files, error: filesError, loading: loadingFiles } = useFetch(
    (signal) => listJsonFiles(analysis.id, signal),
    [analysis.id],
  )
  const [selectedPath, setSelectedPath] = useState('')
  const [unlimitedNodes, setUnlimitedNodes] = useState(false)
  const [collapseState, setCollapseState] = useState({ source: null, paths: [] })
  const activePath = files?.some((f) => f.path === selectedPath) ? selectedPath : files?.[0]?.path ?? ''

  const { data: jsonData, error: jsonError, loading: loadingJson } = useFetch(
    (signal) => (activePath ? getJsonFileContent(analysis.id, activePath, signal) : Promise.resolve(null)),
    [analysis.id, activePath],
  )

  const defaultCollapsed = useMemo(
    () => (jsonData ? collectInitialCollapsedPaths(jsonData) : []),
    [jsonData],
  )
  const collapsedPaths = collapseState.source === jsonData ? collapseState.paths : defaultCollapsed

  function handleToggleCollapse(path) {
    const key = JSON.stringify(path)
    setCollapseState({
      source: jsonData,
      paths: collapsedPaths.includes(key)
        ? collapsedPaths.filter((item) => item !== key)
        : [...collapsedPaths, key],
    })
  }

  if (loadingFiles) return <StateMessage kind="loading" title="Buscando archivos JSON del análisis…" />
  if (filesError) {
    return (
      <StateMessage kind="error" title="No se pudieron listar los archivos JSON">
        {filesError.message}
      </StateMessage>
    )
  }
  if (!files?.length) {
    return (
      <StateMessage kind="empty" title="Sin archivos JSON disponibles">
        No se encontraron ficheros `.json` generados para este análisis.
      </StateMessage>
    )
  }

  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex min-w-64 flex-1 max-w-md flex-col gap-1.5 text-xs">
          <span className="font-semibold text-fg">Archivo JSON</span>
          <select
            value={activePath}
            onChange={(event) => setSelectedPath(event.target.value)}
            className="h-11 rounded-xs border border-border bg-ink px-2.5 font-mono text-xs text-fg focus:border-action"
          >
            {files.map((file) => (
              <option key={file.path} value={file.path}>
                {file.path} ({formatSize(file.size)})
              </option>
            ))}
          </select>
        </label>
        <Checkbox
          label={`Permitir nodos ilimitados (por defecto máx. ${DEFAULT_MAX_NODES})`}
          checked={unlimitedNodes}
          onChange={setUnlimitedNodes}
        />
      </div>

      {unlimitedNodes && (
        <p className="rounded-xs border border-modify/40 bg-ink px-3 py-2 text-xs text-modify">
          Advertencia: desplegar objetos grandes sin límite de nodos puede congelar la pestaña del navegador.
        </p>
      )}

      {loadingJson && <StateMessage kind="loading" title={`Cargando ${activePath}…`} />}
      {jsonError && (
        <StateMessage kind="error" title="No se pudo cargar el archivo JSON">
          {jsonError.message}
        </StateMessage>
      )}

      {!loadingJson && !jsonError && jsonData && (
        <div className="overflow-hidden rounded-xs border border-border bg-ink" style={{ height: 640 }}>
          <JSONCrack
            json={jsonData}
            theme="dark"
            maxRenderableNodes={unlimitedNodes ? Infinity : DEFAULT_MAX_NODES}
            collapsedPaths={collapsedPaths}
            onToggleCollapse={handleToggleCollapse}
            style={{ width: '100%', height: '100%' }}
          />
        </div>
      )}
    </div>
  )
}
