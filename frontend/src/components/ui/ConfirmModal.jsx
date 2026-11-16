import { useEffect } from 'react'
import Button from './Button.jsx'

/** Modal sencillo de confirmación antes de ejecutar una acción destructiva. */
export default function ConfirmModal({
  title,
  message,
  confirmLabel = 'Confirmar',
  busy = false,
  error,
  onConfirm,
  onCancel,
}) {
  useEffect(() => {
    const onKeyDown = (event) => {
      if (event.key === 'Escape' && !busy) onCancel()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [busy, onCancel])

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-ink/80 p-4"
      onClick={(event) => {
        if (event.target === event.currentTarget && !busy) onCancel()
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-modal-title"
        className="w-full max-w-md rounded-sm border border-border bg-surface p-6"
      >
        <h2 id="confirm-modal-title" className="font-display text-xl font-extrabold text-fg">
          {title}
        </h2>
        <p className="mt-2 text-sm text-muted">{message}</p>
        {error && <p className="mt-3 text-xs text-delete">{error}</p>}
        <div className="mt-6 flex justify-end gap-2">
          <Button onClick={onCancel} state={busy ? 'disabled' : 'default'}>
            Cancelar
          </Button>
          <Button onClick={onConfirm} state={busy ? 'loading' : 'danger'}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  )
}
