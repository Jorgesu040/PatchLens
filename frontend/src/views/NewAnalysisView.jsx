import { useEffect, useState } from 'react'
import { createAnalysis } from '../api/analyses.js'
import { ENGINES } from '../constants/stages.js'
import PageHeader from '../components/layout/PageHeader.jsx'
import Button from '../components/ui/Button.jsx'
import Checkbox from '../components/ui/Checkbox.jsx'
import ModelPicker from '../components/ui/ModelPicker.jsx'
import Panel from '../components/ui/Panel.jsx'
import StateMessage from '../components/ui/StateMessage.jsx'
import UploadBox from '../components/ui/UploadBox.jsx'

const STORAGE_KEY = 'patchlens_settings'

function loadSettings() {
  const raw = localStorage.getItem(STORAGE_KEY)
  return raw ? JSON.parse(raw) : {}
}

export default function NewAnalysisView({ onStart }) {
  const saved = loadSettings()
  const [files, setFiles] = useState({ old: null, new: null })
  const [projectName, setProjectName] = useState('')
  const [engines, setEngines] = useState(saved.engines ?? ENGINES)
  const [provider, setProvider] = useState(saved.provider ?? 'api-key')
  const [model, setModel] = useState(saved.model ?? '')
  const [maxIterations, setMaxIterations] = useState(saved.maxIterations ?? 6)
  const [timeout, setTimeoutSeconds] = useState(saved.timeout ?? 1800)
  const [dynamicAnalysis, setDynamicAnalysis] = useState(false)
  const [allowInternet, setAllowInternet] = useState(false)
  const [keepVmDisks, setKeepVmDisks] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({ engines, provider, model, maxIterations, timeout }),
    )
  }, [engines, provider, model, maxIterations, timeout])

  const validLimits = Number(maxIterations) > 0 && Number(timeout) > 0
  const canStart = files.old && files.new && engines.length > 0 && validLimits
  const buttonState = submitting ? 'loading' : canStart ? 'primary' : 'disabled'

  const setFile = (side) => (file) => setFiles((current) => ({ ...current, [side]: file }))

  function toggleEngine(engine, checked) {
    setEngines((current) => ENGINES.filter((item) => (item === engine ? checked : current.includes(item))))
  }

  async function handleStart() {
    const config = {
      oldFile: files.old,
      newFile: files.new,
      projectName: projectName.trim() || `${files.old.name}-vs-${files.new.name}`,
      engines,
      provider,
      model,
      maxIterations: Number(maxIterations),
      timeout: Number(timeout),
    }
    setSubmitting(true)
    setError('')
    try {
      const record = await createAnalysis(config)
      onStart(record)
    } catch (err) {
      setError(err.message)
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <section>
      <PageHeader
        eyebrow="Comparación semántica"
        title="Nuevo análisis"
        intro="Compara dos versiones compiladas y organiza propuestas de cambio, consecuencias funcionales y evidencias en un mismo contexto."
      />

      <div className="grid gap-5">
        <Panel title="Versiones a comparar" description="Orden de referencia para el informe">
          <div className="grid gap-4 md:grid-cols-2">
            <UploadBox
              label="01 / ANTES"
              title="Versión anterior"
              subtitle="Binario ELF x86-64"
              file={files.old}
              onFileChange={setFile('old')}
            />
            <UploadBox
              label="02 / DESPUÉS"
              title="Versión nueva"
              subtitle="Binario ELF x86-64"
              file={files.new}
              onFileChange={setFile('new')}
            />
          </div>
        </Panel>

        <Panel
          title="Opciones de análisis y agente"
          description="Motores de Ghidriff, proveedor/modelo de inferencia y límites de ejecución (Main.py)"
        >
          <div className="grid gap-5">
            <div>
              <p className="mb-2 text-xs font-semibold text-fg">Motores de diferencias</p>
              <div className="flex flex-wrap gap-2">
                {ENGINES.map((engine) => (
                  <Checkbox
                    key={engine}
                    label={engine}
                    checked={engines.includes(engine)}
                    onChange={(checked) => toggleEngine(engine, checked)}
                  />
                ))}
              </div>
            </div>

            <div className="grid gap-2 border-t border-border pt-4">
              <div>
                <Checkbox
                  label="Análisis dinámico con QEMU"
                  checked={dynamicAnalysis}
                  onChange={(checked) => {
                    setDynamicAnalysis(checked)
                    if (!checked) {
                      setAllowInternet(false)
                      setKeepVmDisks(false)
                    }
                  }}
                />
              </div>
              <p className="text-xs text-muted">
                Requiere un anfitrión Linux x86-64 con QEMU y dos ejecutables ELF Linux x86-64.
              </p>
              {dynamicAnalysis && (
                <>
                  <p className="text-xs text-muted">Vista previa. El análisis dinámico aún no se ejecuta.</p>
                  <div>
                    <Checkbox
                      label="Permitir acceso a Internet en la VM"
                      checked={allowInternet}
                      onChange={setAllowInternet}
                    />
                  </div>
                  <div>
                    <Checkbox
                      label="Conservar discos de las máquinas virtuales"
                      checked={keepVmDisks}
                      onChange={setKeepVmDisks}
                    />
                  </div>
                  <p className="text-xs text-muted">
                    Guarda los discos en la carpeta del análisis para volver a arrancar las VM. Ocupa más almacenamiento.
                  </p>
                  <div className="grid gap-4 md:grid-cols-2">
                    <label className="flex flex-col gap-1.5 text-xs">
                      <span className="font-semibold text-fg">Preparación dentro de la VM (opcional)</span>
                      <input
                        type="text"
                        placeholder={'echo "Hola" > input.txt'}
                        className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg placeholder:text-muted focus:border-action"
                      />
                    </label>
                    <label className="flex flex-col gap-1.5 text-xs">
                      <span className="font-semibold text-fg">Argumentos del programa (opcional)</span>
                      <input
                        type="text"
                        placeholder="input.txt"
                        className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg placeholder:text-muted focus:border-action"
                      />
                    </label>
                  </div>
                </>
              )}
            </div>

            <ModelPicker
              provider={provider}
              model={model}
              onProviderChange={setProvider}
              onModelChange={setModel}
            />

            <div className="grid gap-4 md:grid-cols-3">
              <label className="flex flex-col gap-1.5 text-xs">
                <span className="font-semibold text-fg">Nombre del proyecto</span>
                <input
                  type="text"
                  value={projectName}
                  placeholder="Opcional (ej. mi_comparacion)"
                  onChange={(event) => setProjectName(event.target.value)}
                  className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg placeholder:text-muted focus:border-action"
                />
              </label>

              <label className="flex flex-col gap-1.5 text-xs">
                <span className="font-semibold text-fg">Iteraciones máximas</span>
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={maxIterations}
                  onChange={(event) => setMaxIterations(event.target.value)}
                  className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg focus:border-action"
                />
              </label>

              <label className="flex flex-col gap-1.5 text-xs">
                <span className="font-semibold text-fg">Tiempo límite por motor (s)</span>
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={timeout}
                  onChange={(event) => setTimeoutSeconds(event.target.value)}
                  className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg focus:border-action"
                />
              </label>
            </div>
          </div>
        </Panel>

        {error && (
          <StateMessage kind="error" title="No se pudo iniciar el análisis">
            {error}
          </StateMessage>
        )}

        <div className="flex justify-end">
          <Button state={buttonState} onClick={handleStart}>
            Iniciar análisis
          </Button>
        </div>
      </div>
    </section>
  )
}
