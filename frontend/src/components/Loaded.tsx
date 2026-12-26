import type { ReactNode } from 'react'

import type { Load } from '../lib/use-load'
import { Button, ButtonLink } from './Button'
import { ErrorNotice } from './ErrorNotice'
import styles from './Loaded.module.css'

interface LoadedProps<T> {
  from: Load<T>
  children: (data: T) => ReactNode
}

/** Lo que se ha pedido con useLoad. Hasta que llega, dice que está cargando o qué ha fallado. */
export function Loaded<T>({ from, children }: LoadedProps<T>) {
  if (from.status === 'ready') return children(from.data)
  if (from.status === 'loading') {
    return (
      <p role="status" className={styles.loading}>
        Cargando…
      </p>
    )
  }
  return (
    <ErrorNotice error={from.error}>
      {from.error.code === 'not_found' ? (
        <ButtonLink look="second" to="/">
          Ir al inicio
        </ButtonLink>
      ) : (
        <Button onClick={from.retry}>Volver a intentarlo</Button>
      )}
    </ErrorNotice>
  )
}
