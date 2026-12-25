import { useCallback, useEffect, useRef } from 'react'
import { useBlocker, type BlockerFunction } from 'react-router-dom'

import { useSession } from '../lib/session'
import { Button } from './Button'
import { Dialog } from './Dialog'

type Move = Parameters<BlockerFunction>[0]

/**
 * Pregunta antes de salir de una pantalla con cambios (WEB-R009). `hasChanges` se consulta en ese
 * momento, no al dibujar: al guardar se sale enseguida, y ya no hay nada que perder.
 */
export function UnsavedChanges({ hasChanges }: { hasChanges: () => boolean }) {
  const latest = useRef(hasChanges)
  useEffect(() => {
    latest.current = hasChanges
  })
  const blocker = useBlocker(useCallback((move: Move) => isLeaving(move) && latest.current(), []))
  const isOpen = useSession().state.status === 'open'

  useEffect(() => {
    // Con la sesión terminada solo se recarga porque se ha pedido salir o ha entrado otra cuenta, que
    // no puede quedarse viendo esto (AC-205).
    if (!isOpen) return
    // Al cerrar la pestaña o recargar pregunta el navegador, con su propio texto.
    const ask = (event: BeforeUnloadEvent) => {
      if (latest.current()) event.preventDefault()
    }
    window.addEventListener('beforeunload', ask)
    return () => window.removeEventListener('beforeunload', ask)
  }, [isOpen])

  if (blocker.state !== 'blocked') return null
  return (
    <Dialog title="¿Salir sin guardar?" onClose={blocker.reset}>
      <p>Se perderá lo que no has guardado.</p>
      <Button onClick={blocker.reset}>Seguir aquí</Button>
      <Button look="second" onClick={blocker.proceed}>
        Salir sin guardar
      </Button>
    </Dialog>
  )
}

/** Apuntar algo en el historial, como la página que se está viendo, no es irse a otra pantalla. */
function isLeaving({ historyAction, currentLocation, nextLocation }: Move): boolean {
  return historyAction !== 'REPLACE' || currentLocation.pathname !== nextLocation.pathname
}
