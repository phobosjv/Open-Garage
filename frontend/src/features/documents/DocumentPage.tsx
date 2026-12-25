import { useCallback, type ReactNode } from 'react'
import { useParams } from 'react-router-dom'

import { Button, ButtonLink, FileLink, IconLink } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import type { DocumentResponse } from '../../lib/api-types'
import { loadCategories } from '../../lib/categories'
import {
  describeDocument,
  documentsApi,
  downloadUrl,
  FORMAT_NAMES,
  openUrl,
  sizeText,
  viewerPath,
} from '../../lib/documents'
import { useSession } from '../../lib/session'
import { useLoad } from '../../lib/use-load'
import { useSending } from '../../lib/use-sending'
import { canCorrect } from './document-draft'
import { DocumentAnnotations } from './DocumentAnnotations'
import { DocumentLinks } from './DocumentLinks'
import styles from './documents.module.css'
import { PreparationNotice } from './PreparationNotice'

export function DocumentPage() {
  const { id = '' } = useParams()
  const { loaded, setData } = useLoad(
    useCallback((signal: AbortSignal) => documentsApi.get(id, signal), [id]),
  )
  if (loaded.status === 'ready') return <DocumentSheet document={loaded.data} onChange={setData} />
  return (
    <Page title="Documento" parent="/">
      <Loaded from={loaded}>{() => null}</Loaded>
    </Page>
  )
}

interface DocumentSheetProps {
  document: DocumentResponse
  onChange: (document: DocumentResponse) => void
}

function DocumentSheet({ document, onChange }: DocumentSheetProps) {
  const { state } = useSession()
  const { loaded: categories } = useLoad(loadCategories)
  const canChange = 'session' in state && canCorrect(document, state.session.account.role)
  const known = categories.status === 'ready' ? categories.data : []
  const editPath = `/documentos/${document.id}/editar`
  return (
    <Page
      title={document.title}
      tabTitle="Documento"
      parent="/"
      actions={canChange && <IconLink icon="edit" label="Corregir datos" to={editPath} />}
      hero={(heading) => (
        <div>
          {heading}
          <p className={styles.quiet}>{describeDocument(document, known)}</p>
        </div>
      )}
    >
      <FileLinks document={document} />
      {document.is_trashed && <TrashedNotice id={document.id} onRecovered={onChange} />}
      <PreparationNotice document={document} onChange={onChange} />
      {document.description !== null && <p className={styles.text}>{document.description}</p>}
      <DocumentLinks document={document} editPath={canChange ? null : editPath} />
      <FileData document={document} />
      <DocumentAnnotations document={document} />
    </Page>
  )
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

interface TrashedNoticeProps {
  id: string
  onRecovered: (document: DocumentResponse) => void
}

/** Ya no sale al buscar ni en la ficha de sus coches. La papelera entera llega en E9. */
function TrashedNotice({ id, onRecovered }: TrashedNoticeProps) {
  const { isSending, error, send } = useSending()
  const recover = async () => onRecovered(await documentsApi.change(id, { is_trashed: false }))
  return (
    <div className={styles.notice}>
      <p>Este documento está en la papelera.</p>
      {error && <ErrorNotice error={error} />}
      <Button look="link" disabled={isSending} onClick={() => void send(recover)}>
        Recuperar
      </Button>
    </div>
  )
}

function FileData({ document }: { document: DocumentResponse }) {
  const { file, created_at } = document
  const uploadedOn = new Date(created_at).toLocaleDateString('es-ES', { dateStyle: 'long' })
  return (
    <dl className={styles.data}>
      <Datum name="Fichero">
        {FORMAT_NAMES[file.format]}, {sizeText(file.size_bytes)}
      </Datum>
      <Datum name="Subido">{uploadedOn}</Datum>
      <Datum name="Quién lo ve">{audienceText(document)}</Datum>
    </dl>
  )
}

function Datum({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function audienceText({ is_own, is_shared }: DocumentResponse): string {
  if (!is_shared) return 'Solo tu taller'
  return is_own ? 'Todos los talleres' : 'Todos los talleres. Lo comparte otro'
}
