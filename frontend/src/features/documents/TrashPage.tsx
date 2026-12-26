import { useState, type ReactNode } from 'react'

import { ButtonLink } from '../../components/Button'
import { DocumentItem, DocumentItems } from '../../components/DocumentList'
import { DoneNotice } from '../../components/DoneNotice'
import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import type { DocumentResponse } from '../../lib/api-types'
import { loadCategories, type Category } from '../../lib/categories'
import { dayOf } from '../../lib/dates'
import { documentsApi } from '../../lib/documents'
import { useLoad } from '../../lib/use-load'
import { usePages } from '../../lib/use-pages'
import styles from './documents.module.css'
import { TrashActions } from './TrashActions'

const PAGE_SIZE = 20

const loadTrash = (offset: number, signal?: AbortSignal) =>
  documentsApi.list({ trashed: true, limit: PAGE_SIZE, offset }, signal)

/** El último que ha salido de la papelera. */
interface Gone {
  document: DocumentResponse
  isDeleted: boolean
  /** El que iba detrás, para poner el aviso en su sitio. */
  nextId: string | undefined
}

export function TrashPage() {
  const { loaded, remove, more } = usePages(loadTrash)
  const { loaded: categories } = useLoad(loadCategories)
  const [last, setLast] = useState<Gone | null>(null)
  const take = (gone: Gone) => {
    remove(gone.document.id)
    setLast(gone)
  }
  const loadMore = () => {
    // Su aviso ocupa un sitio de la lista, y los que llegan se cuentan por el suyo.
    setLast(null)
    return more.load()
  }
  return (
    <Page title="Papelera" parent="/">
      <p>
        No se vacía sola. Un documento se queda aquí hasta que alguien lo recupera, o hasta que
        quien es responsable del taller lo elimina para siempre.
      </p>
      <Loaded from={loaded}>
        {(page) => (
          <Growing page={page} more={{ ...more, load: loadMore }}>
            <TrashList
              documents={page.items}
              categories={categories.status === 'ready' ? categories.data : []}
              last={last}
              onGone={take}
            />
            {page.total === 0 && <p>No hay nada en la papelera.</p>}
          </Growing>
        )}
      </Loaded>
    </Page>
  )
}

interface TrashListProps {
  documents: readonly DocumentResponse[]
  categories: readonly Category[]
  last: Gone | null
  onGone: (gone: Gone) => void
}

function TrashList({ documents, categories, last, onGone }: TrashListProps) {
  const rows: ReactNode[] = documents.map((document, index) => {
    const gone = { document, nextId: documents[index + 1]?.id }
    return (
      <DocumentItem key={document.id} document={document} categories={categories}>
        <p className={styles.notes}>Subido el {dayOf(document.created_at)}</p>
        <TrashActions
          document={document}
          onRecovered={() => onGone({ ...gone, isDeleted: false })}
          onDeleted={() => onGone({ ...gone, isDeleted: true })}
        />
      </DocumentItem>
    )
  })
  if (last) {
    // Donde estaba: quien va limpiando la lista no pierde por dónde iba.
    const next = documents.findIndex(({ id }) => id === last.nextId)
    const notice = <GoneNotice key={`gone-${last.document.id}`} {...last} />
    rows.splice(next < 0 ? rows.length : next, 0, notice)
  }
  return rows.length > 0 && <DocumentItems>{rows}</DocumentItems>
}

function GoneNotice({ document: { id, title }, isDeleted }: Gone) {
  return (
    <li>
      <DoneNotice>
        {isDeleted ? (
          <p>«{title}» se ha eliminado para siempre.</p>
        ) : (
          <>
            <p>«{title}» vuelve a estar con los demás.</p>
            <ButtonLink look="action" to={`/documentos/${id}`}>
              Ver el documento
            </ButtonLink>
          </>
        )}
      </DoneNotice>
    </li>
  )
}
