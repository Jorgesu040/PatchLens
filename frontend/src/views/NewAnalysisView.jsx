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
const BASE_ADDRESS_RE = /^(?:0[xX][0-9a-fA-F]+|[0-9a-fA-F]*[a-fA-F][0-9a-fA-F]*|[0-9]+)$/
const BSIM_MODES = [
  { id: 'full', label: 'Completo (--bsim-full)' },
  { id: 'standard', label: 'Estándar (--bsim)' },
  { id: 'off', label: 'Desactivado (--no-bsim)' },
]

function loadSettings() {
  const raw = localStorage.getItem(STORAGE_KEY)
  return raw ? JSON.parse(raw) : {}
}

function parseShellArgs(raw) {
  const trimmed = raw.trim()
  if (!trimmed) return []
  const matches = trimmed.match(/(?:[^\s"']+|"[^"]*"|'[^']*')+/g) ?? []
  return matches.map((token) =>
    (token.startsWith('"') && token.endsWith('"')) || (token.startsWith("'") && token.endsWith("'"))
      ? token.slice(1, -1)
      : token,
  )
}

export default function NewAnalysisView({ onStart }) {
  const saved = loadSettings()
  const [files, setFiles] = useState({ old: null, new: null })
  const [projectName, setProjectName] = useState('')
  const [engines, setEngines] = useState(saved.engines ?? ENGINES)
  const [bsimMode, setBsimMode] = useState(saved.bsimMode ?? 'full')
  const [forceDiff, setForceDiff] = useState(saved.forceDiff ?? false)
  const [minFuncLen, setMinFuncLen] = useState(saved.minFuncLen ?? 10)
  const [baseAddress, setBaseAddress] = useState(saved.baseAddress ?? '')
  const [noSymbols, setNoSymbols] = useState(saved.noSymbols ?? false)
  const [provider, setProvider] = useState(saved.provider ?? 'api-key')
  const [model, setModel] = useState(saved.model ?? '')
  const [maxIterations, setMaxIterations] = useState(saved.maxIterations ?? 6)
  const [decompilerTimeout, setDecompilerTimeout] = useState(saved.decompilerTimeout ?? 60)
  const [contextThreshold, setContextThreshold] = useState(saved.contextThreshold ?? 180000)
  const [dynamicAnalysis, setDynamicAnalysis] = useState(saved.dynamicAnalysis ?? false)
  const [allowInternet, setAllowInternet] = useState(saved.allowInternet ?? false)
  const [keepVmDisks, setKeepVmDisks] = useState(saved.keepVmDisks ?? false)
  const [vmPrepare, setVmPrepare] = useState(saved.vmPrepare ?? '')
  const [vmArgs, setVmArgs] = useState(saved.vmArgs ?? '')
  const [vmTimeout, setVmTimeout] = useState(saved.vmTimeout ?? 60)
  const [modelDynamic, setModelDynamic] = useState(saved.modelDynamic ?? false)
  const [modelDynamicInternet, setModelDynamicInternet] = useState(saved.modelDynamicInternet ?? false)
  const [modelDynamicMaxRuns, setModelDynamicMaxRuns] = useState(saved.modelDynamicMaxRuns ?? 2)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    localStorage.setItem(
      STORAGE_KEY,
      JSON.stringify({
        engines,
        bsimMode,
        forceDiff,
        minFuncLen,
        baseAddress,
        noSymbols,
        provider,
        model,
        maxIterations,
        decompilerTimeout,
        contextThreshold,
        dynamicAnalysis,
        allowInternet,
        keepVmDisks,
        vmPrepare,
        vmArgs,
        vmTimeout,
        modelDynamic,
        modelDynamicInternet,
        modelDynamicMaxRuns,
      }),
    )
  }, [
    engines,
    bsimMode,
    forceDiff,
    minFuncLen,
    baseAddress,
    noSymbols,
    provider,
    model,
    maxIterations,
    decompilerTimeout,
    contextThreshold,
    dynamicAnalysis,
    allowInternet,
    keepVmDisks,
    vmPrepare,
    vmArgs,
    vmTimeout,
    modelDynamic,
    modelDynamicInternet,
    modelDynamicMaxRuns,
  ])

  const trimmedBaseAddress = baseAddress.trim()
  const baseAddressValid = !trimmedBaseAddress || BASE_ADDRESS_RE.test(trimmedBaseAddress)
  const validLimits =
    Number(maxIterations) > 0 &&
    Number(decompilerTimeout) > 0 &&
    Number(minFuncLen) > 0 &&
    baseAddressValid &&
    Number(contextThreshold) > 0 &&
    (!dynamicAnalysis || Number(vmTimeout) > 0) &&
    (!modelDynamic || Number(modelDynamicMaxRuns) > 0)
  const canStart = files.old && files.new && engines.length > 0 && validLimits
  const buttonState = submitting ? 'loading' : canStart ? 'primary' : 'disabled'

  const setFile = (side) => (file) => {
    setError('')
    setFiles((current) => ({ ...current, [side]: file }))
  }

  function toggleEngine(engine, checked) {
    setEngines((current) => ENGINES.filter((item) => (item === engine ? checked : current.includes(item))))
  }

  async function handleStart() {
    const config = {
      oldFile: files.old,
      newFile: files.new,
      projectName: projectName.trim() || `${files.old.name}-vs-${files.new.name}`,
      engines,
      bsim: bsimMode !== 'off',
      bsimFull: bsimMode === 'full',
      forceDiff,
      minFuncLen: Number(minFuncLen),
      ...(trimmedBaseAddress ? { baseAddress: trimmedBaseAddress } : {}),
      noSymbols,
      provider,
      model,
      maxIterations: Number(maxIterations),
      decompilerTimeout: Number(decompilerTimeout),
      contextThreshold: Number(contextThreshold),
      dynamicAnalysis:
        dynamicAnalysis || modelDynamic
          ? {
              enabled: dynamicAnalysis,
              ...(dynamicAnalysis
                ? {
                    allow_internet_access: allowInternet,
                    keep_disk: keepVmDisks,
                    scenario: {
                      prepare: vmPrepare.trim(),
                      args: parseShellArgs(vmArgs),
                      timeout: Number(vmTimeout),
                    },
                  }
                : {}),
              model_enabled: modelDynamic,
              model_allow_internet: modelDynamic && modelDynamicInternet,
              model_max_runs: modelDynamic ? Number(modelDynamicMaxRuns) : 0,
            }
          : null,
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

            <div className="grid gap-3 border-t border-border pt-4">
              <p className="text-xs font-semibold text-fg">Opciones de Ghidriff</p>
              <div className="grid gap-4 md:grid-cols-3">
                <label className="flex flex-col gap-1.5 text-xs">
                  <span className="font-semibold text-fg">Correlación BSim (VersionTrackingDiff)</span>
                  <select
                    value={bsimMode}
                    onChange={(event) => setBsimMode(event.target.value)}
                    className="h-11 rounded-xs border border-border bg-ink px-3 text-sm text-fg focus:border-action"
                  >
                    {BSIM_MODES.map((item) => (
                      <option key={item.id} value={item.id}>
                        {item.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="flex flex-col gap-1.5 text-xs">
                  <span className="font-semibold text-fg">Longitud mínima de función</span>
                  <input
                    type="number"
                    min="1"
                    step="1"
                    value={minFuncLen}
                    onChange={(event) => setMinFuncLen(event.target.value)}
                    className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg focus:border-action"
                  />
                </label>

                <label className="flex flex-col gap-1.5 text-xs">
                  <span className="font-semibold text-fg">Dirección base (opcional)</span>
                  <input
                    type="text"
                    value={baseAddress}
                    placeholder="Ej. 0x400000 o 4194304"
                    onChange={(event) => setBaseAddress(event.target.value)}
                    className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg placeholder:text-muted focus:border-action"
                  />
                  {!baseAddressValid && (
                    <span className="text-[11px] text-delete">Usa un valor hexadecimal (0x…) o decimal válido.</span>
                  )}
                </label>
              </div>
              <div className="flex flex-wrap gap-2">
                <Checkbox
                  label="Forzar diff (--force-diff)"
                  checked={forceDiff}
                  onChange={(checked) => {
                    setForceDiff(checked)
                    if (checked) setError('')
                  }}
                />
                <Checkbox
                  label="Sin símbolos (--no-symbols)"
                  checked={noSymbols}
                  onChange={setNoSymbols}
                />
              </div>
              <p className="text-xs text-muted">
                Forzar diff omite la comprobación de SHA-256 idéntico e ignora discrepancias de símbolos o arquitectura.
              </p>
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
                  <div className="grid gap-4 md:grid-cols-3">
                    <label className="flex flex-col gap-1.5 text-xs">
                      <span className="font-semibold text-fg">Preparación dentro de la VM (opcional)</span>
                      <input
                        type="text"
                        value={vmPrepare}
                        onChange={(event) => setVmPrepare(event.target.value)}
                        placeholder={'echo "Hola" > input.txt'}
                        className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg placeholder:text-muted focus:border-action"
                      />
                    </label>
                    <label className="flex flex-col gap-1.5 text-xs">
                      <span className="font-semibold text-fg">Argumentos del programa (opcional)</span>
                      <input
                        type="text"
                        value={vmArgs}
                        onChange={(event) => setVmArgs(event.target.value)}
                        placeholder="input.txt"
                        className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg placeholder:text-muted focus:border-action"
                      />
                    </label>
                    <label className="flex flex-col gap-1.5 text-xs">
                      <span className="font-semibold text-fg">Tiempo límite en VM (s)</span>
                      <input
                        type="number"
                        min="1"
                        step="1"
                        value={vmTimeout}
                        onChange={(event) => setVmTimeout(event.target.value)}
                        className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg focus:border-action"
                      />
                    </label>
                  </div>
                </>
              )}
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <Checkbox
                  label="Permitir al modelo hacer análisis dinámico"
                  checked={modelDynamic}
                  onChange={(checked) => {
                    setModelDynamic(checked)
                    if (!checked) setModelDynamicInternet(false)
                  }}
                />
                <Checkbox
                  label="Permitir que configure el acceso a Internet"
                  checked={modelDynamicInternet}
                  disabled={!modelDynamic}
                  onChange={setModelDynamicInternet}
                />
                <label className="inline-flex min-h-11 items-center gap-2 rounded-xs border border-border bg-ink px-2.5 text-xs">
                  <span className={!modelDynamic ? 'text-muted' : 'text-fg'}>Intentos máx. por turno</span>
                  <input
                    type="number"
                    min="1"
                    step="1"
                    disabled={!modelDynamic}
                    value={modelDynamicMaxRuns}
                    onChange={(event) => setModelDynamicMaxRuns(event.target.value)}
                    className="h-8 w-16 rounded-xs border border-border bg-ink px-2 font-mono text-sm text-fg focus:border-action disabled:opacity-50"
                  />
                </label>
              </div>
            </div>

            <div className="grid gap-2">
              <ModelPicker
                provider={provider}
                model={model}
                onProviderChange={setProvider}
                onModelChange={setModel}
              />
              <p className="rounded-xs border border-border bg-ink px-3 py-2 text-xs text-muted">
                <strong className="text-fg">Recomendación de contexto:</strong> para binarios grandes o con muchos
                cambios, evita modelos con ventanas de contexto menores a <span className="font-mono text-fg">512K</span>{' '}
                tokens. Si usas un modelo con ventana pequeña, prueba a desactivar alguno de los motores de diferencias.
              </p>
            </div>

            <div className="grid gap-4 md:grid-cols-2">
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
                <span className="font-semibold text-fg">Umbral de contexto inicial (tokens)</span>
                <input
                  type="number"
                  min="1"
                  step="1000"
                  value={contextThreshold}
                  onChange={(event) => setContextThreshold(event.target.value)}
                  className="h-11 rounded-xs border border-border bg-ink px-3 font-mono text-sm text-fg focus:border-action"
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
                <span className="font-semibold text-fg">Timeout del descompilador por función (s)</span>
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={decompilerTimeout}
                  onChange={(event) => setDecompilerTimeout(event.target.value)}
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
