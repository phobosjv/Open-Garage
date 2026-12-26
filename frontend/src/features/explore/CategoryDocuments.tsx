import { useCallback } from 'react'

import { Button } from '../../components/Button'
import { DocumentItem, DocumentItems } from '../../components/DocumentList'
import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { UploadLink } from '../../components/UploadLink'
import { countText, type Category } from '../../lib/categories'
import { documentsApi } from '../../lib/documents'
import { useStartSearch } from '../../lib/search-memory'
import { usePages } from '../../lib/use-pages'
import styles from './explore.module.css'
import { WHOSE_FILTERS, type Whose } from './whose'

const PAGE_SIZE = 20

interface CategoryDocumentsProps {
  id: string
  categories: readonly Category[]
  whose: Whose
}

/** Los de una categoría y los de sus subcategorías, del último que se subió al primero. */
export function CategoryDocuments({ id, categories, whose }: CategoryDocumentsProps) {
  const start = useStartSearch()
  const { loaded, more } = usePages(
    useCallback(
      (offset: number, signal?: AbortSignal) => {
        const filter = { category_id: id, ...WHOSE_FILTERS[whose] }
        return documentsApi.list({ ...filter, limit: PAGE_SIZE, offset }, signal)
      },
      [id, whose],
    ),
  )
  const total = loaded.status === 'ready' ? loaded.data.total : 0
  return (
    <section className={styles.documents}>
      <div className={styles.header}>
        <h2>{total === 0 ? 'Documentos' : countText(total)}</h2>
        <Button look="shortcut" onClick={() => start({ categoryId: id })}>
          Buscar aquí
        </Button>
      </div>
      <Loaded from={loaded}>
        {(page) =>
          page.total === 0 ? (
            <NoDocuments id={id} whose={whose} />
          ) : (
            <Growing page={page} more={more}>
              <DocumentItems>
                {page.items.map((one) => (
                  <DocumentItem key={one.id} document={one} categories={categories} />
                ))}
              </DocumentItems>
            </Growing>
          )
        }
      </Loaded>
    </section>
  )
}

const NOTHING_HERE: Record<Whose, string> = {
  all: 'Aún no hay ninguno en esta categoría.',
  own: 'Tu taller aún no tiene ninguno en esta categoría.',
  shared: 'No hay ninguno compartido en esta categoría.',
}

function NoDocuments({ id, whose }: { id: string; whose: Whose }) {
  return (
    <>
      <p>{NOTHING_HERE[whose]}</p>
      {/* Lo que se sube es solo del taller: no serviría para que hubiera alguno compartido. */}
      {whose !== 'shared' && <UploadLink categoryId={id} />}
    </>
  )
}
