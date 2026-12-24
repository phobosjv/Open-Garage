import { Button } from '../components/Button'
import { ErrorNotice } from '../components/ErrorNotice'
import { KeyTag } from '../components/KeyTag'
import type { ApiError } from '../lib/api'
import { APP_NAME } from '../lib/app-name'
import styles from './StartPage.module.css'

/** Mientras se averigua quién es, o si el servidor no contesta. */
export function StartPage({ error, onRetry }: { error?: ApiError; onRetry: () => void }) {
  return (
    <main className={styles.start}>
      <KeyTag size="big">{APP_NAME}</KeyTag>
      {error ? (
        <ErrorNotice error={error}>
          <Button onClick={onRetry}>Volver a intentarlo</Button>
        </ErrorNotice>
      ) : (
        <p role="status">Cargando…</p>
      )}
    </main>
  )
}
