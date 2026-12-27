import { useEffect } from 'react'

import { KeyTag } from '../components/KeyTag'
import { toApiError } from '../lib/api'
import { APP_NAME } from '../lib/app-name'
import { sessionApi } from '../lib/session'
import { reloadAt } from './SessionProvider'
import styles from './StartPage.module.css'

/** Cada cuánto se pregunta si ya ha terminado (ops_contracts.md, «Mantenimiento»). */
export const RESTORING_CHECK_MS = 10_000

/**
 * Mientras se restaura una copia, nadie puede usar la web, ni siquiera entrar (OPS-R009). Sin menú:
 * lo que se viera ya no valdría.
 */
export function RestoringPage() {
  useEffect(() => {
    const timer = setInterval(() => void checkAgain(), RESTORING_CHECK_MS)
    return () => clearInterval(timer)
  }, [])
  return (
    <main className={styles.start}>
      <KeyTag size="big">{APP_NAME}</KeyTag>
      <h1>Se está restaurando una copia</h1>
      <p>Vuelve a intentarlo en unos minutos. Cuando termine, esta página cambiará sola.</p>
    </main>
  )
}

/**
 * Cuando la API vuelve a contestar, la web empieza de cero: restaurar cierra todas las sesiones, y
 * los datos ya no son los de antes. Sin conexión, o con el servidor arrancando, se sigue esperando.
 */
async function checkAgain() {
  try {
    await sessionApi.current()
  } catch (cause) {
    const { status } = toApiError(cause)
    if (status === null || status >= 500) return
  }
  reloadAt.start()
}
