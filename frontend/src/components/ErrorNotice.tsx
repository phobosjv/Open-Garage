import type { ReactNode } from 'react'

import type { ApiError } from '../lib/api'
import styles from './ErrorNotice.module.css'

interface ErrorNoticeProps {
  error: ApiError
  /** Qué se puede hacer: volver a intentarlo, ir a otro sitio... */
  children?: ReactNode
}

/** Un fallo, donde ha ocurrido (WEB-R005). Un lector de pantalla lo lee en cuanto aparece. */
export function ErrorNotice({ error, children }: ErrorNoticeProps) {
  return (
    <div className={styles.notice} role="alert">
      <p>
        {error.message}
        {error.requestId && (
          <>
            {' '}
            <code className={styles.request}>{error.requestId}</code>
          </>
        )}
      </p>
      {children}
    </div>
  )
}
