import { useEffect, useRef, useState } from 'react'
import Button from '../ui/Button.jsx'
import TextBox from '../ui/TextBox.jsx'
import ToolCallBox from '../ui/ToolCallBox.jsx'

/**
 * Conversación con el agente.
 * `messages`: [{ id, role: 'user' | 'agent', kind: 'text' | 'tool', text?, tool? }]
 * El agente se muestra a la izquierda; el usuario, a la derecha.
 */
export default function Chat({ messages, onSend, busy = false, statusText }) {
  const [text, setText] = useState('')
  const listRef = useRef(null)

  useEffect(() => {
    const el = listRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages.length, busy, statusText])

  function handleSubmit(event) {
    event.preventDefault()
    const value = text.trim()
    if (!value) return
    onSend(value)
    setText('')
  }

  return (
    <div className="flex min-h-[28rem] flex-col gap-4">
      <ol ref={listRef} aria-live="polite" className="flex max-h-[34rem] flex-1 flex-col gap-3 overflow-y-auto pr-2">
        {messages.map((message) => (
          <li
            key={message.id}
            className={`w-full max-w-[83%] ${message.role === 'user' ? 'self-end' : 'self-start'}`}
          >
            {message.kind === 'tool' ? (
              <ToolCallBox {...message.tool} />
            ) : (
              <TextBox role={message.role}>{message.text}</TextBox>
            )}
          </li>
        ))}
        {busy && (
          <li className="w-fit max-w-[83%] self-start rounded-xl rounded-bl-xs border border-border bg-ink px-3.5 py-2.5 animate-status-fade motion-reduce:animate-none">
            <div key={statusText || 'dots'} className="animate-status-fade motion-reduce:animate-none">
              {statusText ? (
                <p className="text-xs break-words text-muted">{statusText}</p>
              ) : (
                <div role="status" aria-label="Escribiendo respuesta" className="flex items-center gap-1.5 py-1">
                  {[0, 150, 300].map((delay) => (
                    <span
                      key={delay}
                      style={{ animationDelay: `${delay}ms` }}
                      className="size-1.5 rounded-full bg-muted animate-dot-wave motion-reduce:animate-none"
                    />
                  ))}
                </div>
              )}
            </div>
          </li>
        )}
      </ol>

      {!messages.length && (
        <p className="text-sm text-muted">Pregunta por los cambios detectados o por lo que queda sin comprobar.</p>
      )}

      <form onSubmit={handleSubmit} className="grid grid-cols-[minmax(0,1fr)_auto] gap-2">
        <label htmlFor="chat-input" className="sr-only">
          Pregunta sobre este análisis
        </label>
        <input
          id="chat-input"
          type="text"
          autoComplete="off"
          placeholder="Pregunta sobre los cambios…"
          value={text}
          disabled={busy}
          onChange={(event) => setText(event.target.value)}
          className="h-11 min-w-0 rounded-xs border border-border bg-ink px-3 text-sm placeholder:text-muted focus:border-action"
        />
        <Button type="submit" state={busy ? 'loading' : 'primary'}>
          Enviar
        </Button>
      </form>
    </div>
  )
}
