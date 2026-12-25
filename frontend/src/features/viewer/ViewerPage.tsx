import { useCallback } from 'react'
import { useParams } from 'react-router-dom'

import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import type { DocumentResponse } from '../../lib/api-types'
import { documentsApi, isPhoto, openUrl, viewerPath } from '../../lib/documents'
import { useLoad } from '../../lib/use-load'
import { DocumentLinks } from './MoreOptions'
import { PdfScreen } from './PdfScreen'
import { PhotoScreen } from './PhotoScreen'

export function ViewerPage() {
  const { id = '' } = useParams()
  const { loaded } = useLoad(
    useCallback((signal: AbortSignal) => documentsApi.get(id, signal), [id]),
  )
  if (loaded.status !== 'ready') {
    return (
      <Page title="Documento" parent={`/documentos/${id}`}>
        <Loaded from={loaded}>{() => null}</Loaded>
      </Page>
    )
  }
  const document = loaded.data
  if (viewerPath(document) === null) return <NotShownHere document={document} />
  return isPhoto(document) ? <PhotoScreen document={document} /> : <PdfScreen document={document} />
}

/** Solo se llega escribiendo la dirección: la ficha no ofrece verlo aquí. */
function NotShownHere({ document }: { document: DocumentResponse }) {
  const text =
    openUrl(document) === null
      ? 'Todavía no se puede abrir. Ya puedes descargarlo.'
      : 'Este documento se abre en otra pestaña.'
  return (
    <Page title={document.title} tabTitle="Documento" parent={`/documentos/${document.id}`}>
      <p>{text}</p>
      <DocumentLinks document={document} />
    </Page>
  )
}
