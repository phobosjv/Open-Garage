import { useCallback, useState } from 'react'
import { useParams } from 'react-router-dom'

import { ButtonLink, FileLink, IconLink } from '../../components/Button'
import { DoneNotice } from '../../components/DoneNotice'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import type { DocumentResponse } from '../../lib/api-types'
import { loadCategories } from '../../lib/categories'
import { dayOf, plainDayOf } from '../../lib/dates'
import {
  describeDocument,
  documentsApi,
  downloadUrl,
  FORMAT_NAMES,
  openUrl,
  sizeText,
  viewerPath,
} from '../../lib/documents'
import { useGoBack } from '../../lib/navigation'
import { useForgetDocuments } from '../../lib/search-memory'
import { useRole } from '../../lib/session'
import { useLoad } from '../../lib/use-load'
import { Datum } from './Datum'
import { canCorrect } from './document-draft'
import { DocumentAnnotations } from './DocumentAnnotations'
import { DocumentLinks } from './DocumentLinks'
import { DocumentMenu } from './DocumentMenu'
import styles from './documents.module.css'
import { ExpiryNotice } from './ExpiryNotice'
import { PreparationNotice } from './PreparationNotice'
import { RecoverButton, TrashActions } from './TrashActions'

export function DocumentPage() {
  const { id = '' } = useParams()
  const { loaded, change } = useLoad(
    useCallback((signal: AbortSignal) => documentsApi.get(id, signal), [id]),
  )
  if (loaded.status === 'ready') return <DocumentSheet document={loaded.data} onChange={change} />
  return (
    <Page title="Documento" parent="/">
      <Loaded from={loaded}>{() => null}</Loaded>
    </Page>
  )
}

interface DocumentSheetProps {
  document: DocumentResponse
  /** A partir de lo que haya en ese momento: lo que llega a la vez no se pisa. */
  onChange: (update: (now: DocumentResponse) => DocumentResponse) => void
}

function DocumentSheet({ document, onChange }: DocumentSheetProps) {
  const { loaded: categories } = useLoad(loadCategories)
  const canChange = canCorrect(document, useRole())
  const { done, onShared, onTrash, onRecovered } = useWhatIsDone({ document, onChange })
  const known = categories.status === 'ready' ? categories.data : []
  const hasMenu = document.is_own && !document.is_trashed
  const editPath = `/documentos/${document.id}/editar`
  return (
    <Page
      title={document.title}
      tabTitle="Documento"
      parent="/"
      actions={
        <div className={styles.actions}>
          {canChange && <IconLink icon="edit" label="Corregir datos" to={editPath} />}
          {hasMenu && <DocumentMenu {...{ document, onShared, onTrash }} />}
        </div>
      }
      hero={(heading) => (
        <div>
          {heading}
          <p className={styles.quiet}>{describeDocument(document, known)}</p>
        </div>
      )}
    >
      <FileLinks document={document} />
      <ExpiryNotice document={document} />
      <StateNotice {...{ document, done, onRecovered }} />
      <PreparationNotice
        document={document}
        // Pudo preguntarlo antes de compartirlo o de enviarlo a la papelera: lo demás no vale.
        onChange={({ preparation }) => onChange((now) => ({ ...now, preparation }))}
      />
      {document.description !== null && <p className={styles.text}>{document.description}</p>}
      <DocumentLinks document={document} editPath={canChange ? null : editPath} />
      <FileData document={document} />
      <DocumentAnnotations document={document} />
    </Page>
  )
}

type Done = 'shared' | 'unshared' | 'trashed' | 'recovered'

const DONE_TEXTS: Record<Done, string> = {
  shared: 'Ahora lo ven todos los talleres.',
  unshared: 'Ya solo lo ve tu taller.',
  trashed: 'Enviado a la papelera. Ya no sale al buscar ni en la ficha de sus coches.',
  recovered: 'El documento vuelve a estar con los demás.',
}

/** Lo último que se ha hecho con él desde aquí, y cómo se apunta. */
function useWhatIsDone({ document, onChange }: DocumentSheetProps) {
  const [done, setDone] = useState<Done | null>(null)
  const forgetDocuments = useForgetDocuments()
  const settle = (changes: Partial<DocumentResponse>, what: Done) => {
    onChange((now) => ({ ...now, ...changes }))
    setDone(what)
  }
  const onShared = (is_shared: boolean) => settle({ is_shared }, is_shared ? 'shared' : 'unshared')
  const onTrash = async () => {
    const trashed = await documentsApi.change(document.id, { is_trashed: true })
    forgetDocuments()
    settle(trashed, 'trashed')
  }
  const onRecovered = (recovered: DocumentResponse) => settle(recovered, 'recovered')
  return { done, onShared, onTrash, onRecovered }
}

function FileLinks({ document }: { document: DocumentResponse }) {
  const url = openUrl(document)
  const viewer = viewerPath(document)
  return (
    <div className={styles.pair}>
      {viewer !== null && (
        <ButtonLink look="main" to={viewer}>
          Abrir
        </ButtonLink>
      )}
      {viewer === null && url !== null && (
        <FileLink look="main" href={url}>
          Abrir
        </FileLink>
      )}
      <FileLink look={url === null ? 'main' : 'second'} href={downloadUrl(document.id)} isDownload>
        Descargar
      </FileLink>
    </div>
  )
}

interface StateNoticeProps {
  document: DocumentResponse
  done: Done | null
  onRecovered: (document: DocumentResponse) => void
}

/** Lo que se acaba de hacer, o que está en la papelera. */
function StateNotice({ document, done, onRecovered }: StateNoticeProps) {
  const goBack = useGoBack('/papelera')
  if (document.is_trashed && done !== 'trashed') {
    return (
      <div className={styles.notice}>
        <p>Este documento está en la papelera.</p>
        <TrashActions document={document} onRecovered={onRecovered} onDeleted={goBack} />
      </div>
    )
  }
  if (done === null) return null
  return (
    <DoneNotice key={done}>
      <p>{DONE_TEXTS[done]}</p>
      {done === 'trashed' && (
        <div className={styles.add}>
          <RecoverButton id={document.id} onRecovered={onRecovered}>
            Deshacer
          </RecoverButton>
          <ButtonLink look="action" to="/papelera">
            Ver la papelera
          </ButtonLink>
        </div>
      )}
    </DoneNotice>
  )
}

function FileData({ document }: { document: DocumentResponse }) {
  const { file, created_at, issued_on, expires_on } = document
  return (
    <dl className={styles.data}>
      {issued_on !== null && <Datum name="Fecha">{plainDayOf(issued_on)}</Datum>}
      {expires_on !== null && <Datum name="Caduca">{plainDayOf(expires_on)}</Datum>}
      <Datum name="Fichero">
        {FORMAT_NAMES[file.format]}, {sizeText(file.size_bytes)}
      </Datum>
      <Datum name="Subido">{dayOf(created_at)}</Datum>
      <Datum name="Quién lo ve">{audienceText(document)}</Datum>
    </dl>
  )
}

function audienceText({ is_own, is_shared }: DocumentResponse): string {
  if (!is_shared) return 'Solo tu taller'
  return is_own ? 'Todos los talleres' : 'Todos los talleres. Lo comparte otro'
}
