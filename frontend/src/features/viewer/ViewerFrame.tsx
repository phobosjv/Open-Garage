import type { ReactNode } from 'react'

import { Button } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import { FullScreenPage } from '../../components/Page'
import type { ApiError } from '../../lib/api'
import type { DocumentResponse } from '../../lib/api-types'
import { sizeText } from '../../lib/documents'
import { AnnotationsButton, type AnnotationsButtonProps } from './AnnotationsButton'
import { DocumentLinks, MoreOptions, type MoreOptionsProps } from './MoreOptions'
import type { Failure } from './use-pdf'
import styles from './viewer.module.css'

interface ViewerFrameProps extends MoreOptionsProps, Pick<AnnotationsButtonProps, 'onPage'> {
  /** El botón de buscar, donde haya páginas. */
  search?: ReactNode
  footer: ReactNode
  children: ReactNode
}

/** Lo que rodea a lo que se está viendo, sea un PDF o una foto. */
export function ViewerFrame(props: ViewerFrameProps) {
  const { search, onPage, footer, children, ...options } = props
  const { document, page } = options
  const { id, title } = document
  return (
    <FullScreenPage
      title={title}
      tabTitle="Documento"
      parent={`/documentos/${id}`}
      actions={
        <div className={styles.actions}>
          {search}
          <AnnotationsButton document={document} page={page} onPage={onPage} />
          <MoreOptions {...options} />
        </div>
      }
      footer={footer}
    >
      {children}
    </FullScreenPage>
  )
}

const FAILURE_TEXTS: Record<Failure, string> = {
  password: 'Este PDF tiene contraseña. Ábrelo en otra pestaña.',
  unreadable: 'No se puede mostrar aquí. Prueba a abrirlo en otra pestaña o a descargarlo.',
  not_loaded: 'El visor no ha llegado a cargarse. Recarga la página para volver a intentarlo.',
}

interface ProgressProps {
  document: DocumentResponse
  /** Ya se ve algo. Hasta entonces dice cuánto ha llegado. */
  isDrawn: boolean
  bytes: number
  failure: Failure | null
  /** Lo que ha impedido traer una parte. Lo que ya se veía sigue ahí. */
  lost: ApiError | null
  onRetry: () => void
}

/** Encima de las páginas: que está cargando, o qué lo impide y qué se puede hacer (WEB-R005). */
export function Progress({ document, isDrawn, bytes, failure, lost, onRetry }: ProgressProps) {
  if (failure !== null) {
    return (
      <div className={styles.notice} role="alert">
        <p>{FAILURE_TEXTS[failure]}</p>
        {failure === 'not_loaded' ? (
          <Button onClick={() => window.location.reload()}>Recargar la página</Button>
        ) : (
          <DocumentLinks document={document} />
        )}
      </div>
    )
  }
  if (lost !== null) {
    return (
      <div className={styles.notice}>
        <ErrorNotice error={lost}>
          {lost.code === 'not_found' ? (
            <DocumentLinks document={document} />
          ) : (
            <Button onClick={onRetry}>Volver a intentarlo</Button>
          )}
        </ErrorNotice>
      </div>
    )
  }
  if (isDrawn) return null
  return (
    <p className={styles.loading} role="status">
      Cargando… {bytes > 0 && <span aria-hidden="true">{sizeText(bytes)}</span>}
    </p>
  )
}
