import { useCallback, useEffect, useRef, useState } from 'react'

import { IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { Growing, type More } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { MatchText } from '../../components/MatchText'
import { SearchBox } from '../../components/SearchBox'
import type { DocumentResponse } from '../../lib/api-types'
import { searchApi, wordsIn, type FoundPlace } from '../../lib/search'
import type { Load, Memory } from '../../lib/use-load'
import { usePages, type Page } from '../../lib/use-pages'
import styles from './viewer.module.css'

const PAGE_SIZE = 50
const NO_PLACES: Page<FoundPlace> = { items: [], total: 0 }

/** Lo que se ha buscado, con lo que ya ha llegado: sigue ahí al volver a abrir la ventana. */
interface Run {
  text: string
  places: Memory<Page<FoundPlace>>
}

interface SearchInsideProps {
  document: DocumentResponse
  /** Las palabras con las que se ha llegado aquí, si se viene de una búsqueda. */
  firstText: string
  /** Todavía no se puede ir a ninguna página. */
  disabled: boolean
  onGo: (page: number, words: readonly string[]) => void
}

/** «Buscar en este documento»: todos los sitios en los que están las palabras (AC-021). */
export function SearchInside({ document, firstText, disabled, onGo }: SearchInsideProps) {
  const [isOpen, setOpen] = useState(false)
  const [run, setRun] = useState<Run | null>(
    firstText === '' ? null : { text: firstText, places: {} },
  )
  const [lastId, setLastId] = useState<string | null>(null)
  const close = () => setOpen(false)
  return (
    <>
      <IconButton
        icon="search"
        label="Buscar en este documento"
        disabled={disabled}
        onClick={() => setOpen(true)}
      />
      {isOpen && (
        <Dialog title="Buscar dentro" onClose={close}>
          <Finder
            document={document}
            run={run}
            lastId={lastId}
            onSearch={(text) => {
              setRun({ text, places: {} })
              setLastId(null)
            }}
            onGo={({ id, page }, words) => {
              close()
              setLastId(id)
              if (page !== null) onGo(page, words)
            }}
          />
        </Dialog>
      )}
    </>
  )
}

interface FinderProps {
  document: DocumentResponse
  run: Run | null
  /** El último sitio al que se ha ido. */
  lastId: string | null
  onSearch: (text: string) => void
  onGo: (place: FoundPlace, words: readonly string[]) => void
}

function Finder({ document, run, lastId, onSearch, onGo }: FinderProps) {
  const [text, setText] = useState(run?.text ?? '')
  const { loaded, more } = usePlaces(document.id, run)
  const textError = textErrorOf(loaded)
  const { box, results } = useKeyboard(run === null)
  const search = () => {
    if (text.trim() === '') return
    onSearch(text.trim())
    results.current?.focus()
  }
  return (
    <div ref={box} className={styles.finder}>
      <SearchBox
        label="Buscar en este documento"
        text={text}
        onChange={setText}
        onSearch={search}
        error={textError}
      />
      <div
        ref={results}
        className={styles.results}
        role="region"
        aria-label="Resultados"
        tabIndex={-1}
      >
        <p role="status" className={styles.count}>
          {run !== null && loaded.status === 'ready' && countText(loaded.data.total)}
        </p>
        {run !== null && textError === null && (
          <Results document={document} loaded={loaded} more={more} lastId={lastId} onGo={onGo} />
        )}
      </div>
    </div>
  )
}

interface ResultsProps extends Pick<FinderProps, 'document' | 'lastId' | 'onGo'> {
  loaded: Load<Page<FoundPlace>>
  more: More
}

function Results({ document, loaded, more, lastId, onGo }: ResultsProps) {
  return (
    <Loaded from={loaded}>
      {(page) => (
        <Growing page={page} more={more}>
          {!isAllRead(document) && (
            <p>Su texto no se ha leído entero: puede estar en más páginas.</p>
          )}
          <Places page={page} lastId={lastId} onGo={onGo} />
        </Growing>
      )}
    </Loaded>
  )
}

function usePlaces(documentId: string, run: Run | null) {
  const load = useCallback(
    async (offset: number, signal?: AbortSignal) =>
      run === null
        ? NO_PLACES
        : searchApi.inside(documentId, run.text, { limit: PAGE_SIZE, offset }, signal),
    [documentId, run],
  )
  return usePages(load, run?.places)
}

/** Sin nada buscado, se empieza escribiendo. Al buscar, pasa a los resultados: un móvil los taparía. */
function useKeyboard(isEmpty: boolean) {
  const box = useRef<HTMLDivElement>(null)
  const results = useRef<HTMLDivElement>(null)
  const [startsEmpty] = useState(isEmpty)
  useEffect(() => {
    if (startsEmpty) box.current?.querySelector('input')?.focus()
  }, [startsEmpty])
  return { box, results }
}

/** Lo que el servidor dice de lo escrito va junto a la caja. */
function textErrorOf(loaded: Load<unknown>): string | null {
  if (loaded.status !== 'failed') return null
  return loaded.error.fields.includes('text') ? loaded.error.message : null
}

function countText(total: number): string {
  if (total === 0) return 'Nada con esas palabras en este documento.'
  return total === 1 ? '1 resultado' : `${total.toLocaleString('es-ES')} resultados`
}

function isAllRead({ preparation }: DocumentResponse): boolean {
  return preparation.state === 'ready' && preparation.has_text && !preparation.is_partial
}

interface PlacesProps extends Pick<FinderProps, 'lastId' | 'onGo'> {
  page: Page<FoundPlace>
}

/** Lo que no dice en qué página está, como una anotación del documento entero, solo se lee. */
function Places({ page: { items }, lastId, onGo }: PlacesProps) {
  if (items.length === 0) return null
  return (
    <ul role="list" className={styles.places}>
      {items.map((place) => (
        <li key={place.id}>
          <MatchText
            match={place}
            onClick={place.page === null ? undefined : () => onGo(place, wordsIn(items))}
            isLast={place.id === lastId}
          />
        </li>
      ))}
    </ul>
  )
}
