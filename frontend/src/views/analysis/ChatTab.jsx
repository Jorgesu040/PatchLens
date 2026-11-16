import { useEffect, useState } from 'react'
import { getTraces, sendMessage } from '../../api/analyses.js'
import Chat from '../../components/chat/Chat.jsx'
import ModelPicker from '../../components/ui/ModelPicker.jsx'

/**
 * Conversación sobre el análisis. Los mensajes se guardan en el propio análisis
 * para no perderlos al cambiar de pestaña. Respuesta esperada: { messages: [...] }.
 */
export default function ChatTab({ analysis, onUpdate }) {
  const [busy, setBusy] = useState(false)
  const [logStart, setLogStart] = useState(analysis.logs.length)
  const [provider, setProvider] = useState(analysis.config.provider)
  const [model, setModel] = useState(analysis.config.model ?? '')

  useEffect(() => {
    if (!busy) return
    const timer = setInterval(async () => {
      const traces = await getTraces(analysis.id)
      onUpdate((record) => ({ ...record, logs: traces.logs }))
    }, 1000)
    return () => clearInterval(timer)
  }, [busy, analysis.id, onUpdate])

  const addMessage = (message) =>
    onUpdate((record) => ({
      ...record,
      config: { ...record.config, provider, model: model || null },
      messages: [...record.messages, { id: crypto.randomUUID(), ...message }],
    }))

  function handleProviderChange(nextProvider) {
    setProvider(nextProvider)
    setModel('')
  }

  async function handleSend(text) {
    setLogStart(analysis.logs.length)
    addMessage({ role: 'user', kind: 'text', text })
    setBusy(true)
    try {
      const reply = await sendMessage(analysis.id, {
        text,
        provider,
        model: model || null,
      })
      reply.messages.forEach(addMessage)
    } catch (error) {
      addMessage({ role: 'agent', kind: 'text', text: `No se pudo obtener respuesta: ${error.message}` })
    } finally {
      try {
        const traces = await getTraces(analysis.id)
        onUpdate((record) => ({ ...record, logs: traces.logs }))
      } catch {
        // Ignorar errores al sincronizar trazas tras finalizar el turno.
      }
      setBusy(false)
    }
  }

  const latestLog = analysis.logs.slice(logStart).at(-1)?.text
  const statusText = latestLog === 'Redactando respuesta final...' ? '' : latestLog

  return (
    <div className="flex flex-col gap-5">
      <ModelPicker
        provider={provider}
        model={model}
        onProviderChange={handleProviderChange}
        onModelChange={setModel}
      />
      <Chat
        messages={analysis.messages}
        onSend={handleSend}
        busy={busy}
        statusText={statusText}
      />
    </div>
  )
}
