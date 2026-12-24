import { useState, type ReactNode } from 'react'

import { Button, IconButton } from '../../components/Button'
import { DocumentList } from '../../components/DocumentList'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Icon } from '../../components/Icon'
import { Loaded } from '../../components/Loaded'
import { VehicleRows } from '../../components/VehicleRow'
import type { ApiError } from '../../lib/api'
import { categoryPath, type Category } from '../../lib/categories'
import { DOCUMENT_KIND_NAMES } from '../../lib/documents'
import {
  asksForDocuments,
  asksForWorkshop,
  hasFilter,
  phoneText,
  type Criteria,
  type Customer,
  type DocumentPage,
} from '../../lib/search'
import { useGrowingList } from '../../lib/use-growing-list'
import type { Load } from '../../lib/use-load'
import type { Page } from '../../lib/use-pages'
import { FilterDialog } from './FilterDialog'
import styles from './search.module.css'
import type { Results } from './use-results'

interface Names {
  title: string
  one: string
  many: string
}
const VEHICLES = { title: 'Coches', one: 'coche', many: 'coches' }
const CUSTOMERS = { title: 'Clientes', one: 'cliente', many: 'clientes' }
const DOCUMENTS = { title: 'Documentos', one: 'documento', many: 'documentos' }

function countOf(total: number, { one, many }: Names): string {
  if (total === 0) return `ningún ${one}`
  return `${total.toLocaleString('es-ES')} ${total === 1 ? one : many}`
}

interface GroupsProps {
  criteria: Criteria
  categories: Load<Category[]>
  /** Cambia algo de la búsqueda y la repite. */
  onChange: (changes: Partial<Criteria>) => void
}

/** Lo encontrado, en tres grupos que llegan por separado. Si uno falla, los demás se ven (AC-103). */
export function ResultGroups({ results, ...rest }: GroupsProps & { results: Results }) {
  const { vehicles, customers, documents } = results
  const inWorkshop = asksForWorkshop(rest.criteria)
  const all = inWorkshop ? [vehicles, customers, documents] : [documents]
  const failed = all.flatMap(({ loaded }) => (loaded.status === 'failed' ? [loaded] : []))
  const [first] = failed
  if (inWorkshop && first && failed.length === all.length) {
    return (
      <ErrorNotice error={first.error}>
        <Button onClick={() => failed.forEach(({ retry }) => retry())}>Volver a intentarlo</Button>
      </ErrorNotice>
    )
  }
  const isEmpty = all.every(({ loaded }) => loaded.status === 'ready' && loaded.data.total === 0)
  return (
    <>
      <Summary criteria={rest.criteria} results={results} />
      <div className={styles.groups}>
        <div className={styles.workshop}>
          <WorkshopGroup names={VEHICLES} {...vehicles}>
            {(items) => <VehicleRows vehicles={items} />}
          </WorkshopGroup>
          <WorkshopGroup names={CUSTOMERS} {...customers}>
            {(items) => <CustomerRows customers={items} />}
          </WorkshopGroup>
        </div>
        <DocumentGroup {...rest} {...documents} />
      </div>
      {inWorkshop && isEmpty && (
        <p className={styles.quiet}>Tampoco hay coches ni clientes con esas palabras.</p>
      )}
    </>
  )
}

/** Para un lector de pantalla: cuánto se ha encontrado, dicho de una vez cuando ha llegado todo. */
function Summary({ criteria, results }: { criteria: Criteria; results: Results }) {
  const groups: [Names, Load<Page<unknown>>][] = [[DOCUMENTS, results.documents.loaded]]
  if (asksForWorkshop(criteria)) {
    groups.unshift([VEHICLES, results.vehicles.loaded], [CUSTOMERS, results.customers.loaded])
  }
  const isLoading = groups.some(([, { status }]) => status === 'loading')
  const counts = groups.flatMap(([names, loaded]) =>
    loaded.status === 'ready' ? [countOf(loaded.data.total, names)] : [],
  )
  return (
    <p className={styles.hidden} role="status">
      {asksForDocuments(criteria) && !isLoading && new Intl.ListFormat('es').format(counts)}
    </p>
  )
}

interface More {
  isLoading: boolean
  error: ApiError | null
  load: () => Promise<void>
}

interface WorkshopGroupProps<T> {
  names: Names
  loaded: Load<Page<T>>
  more: More
  children: (items: T[]) => ReactNode
}

/** Los coches o los clientes. Mientras no haya ninguno, no ocupa sitio. */
function WorkshopGroup<T>({ names, loaded, more, children }: WorkshopGroupProps<T>) {
  if (loaded.status === 'loading') return null
  if (loaded.status === 'failed') {
    return (
      <section className={styles.group}>
        <h2>{names.title}</h2>
        <Loaded from={loaded}>{() => null}</Loaded>
      </section>
    )
  }
  const { items, total } = loaded.data
  if (total === 0) return null
  return (
    <section className={styles.group}>
      <h2>{countOf(total, names)}</h2>
      <Growing page={loaded.data} more={more} label="Ver todos">
        {children(items)}
      </Growing>
    </section>
  )
}

interface GrowingProps {
  page: Page<unknown>
  more: More
  label?: string
  children: ReactNode
}

/** Una lista y, si faltan por ver, el botón que los trae. */
export function Growing({ page, more, label = 'Ver más', children }: GrowingProps) {
  const { items, total } = page
  const box = useGrowingList(items.length)
  return (
    <>
      <div ref={box} className={styles.growing}>
        {children}
      </div>
      {more.error && <ErrorNotice error={more.error} />}
      {items.length < total && (
        <Button look="second" disabled={more.isLoading} onClick={() => void more.load()}>
          {label}
        </Button>
      )}
    </>
  )
}

function CustomerRows({ customers }: { customers: readonly Customer[] }) {
  return (
    <ul role="list" className={styles.customers}>
      {customers.map(({ id, name, phone }) => (
        <li key={id}>
          <div>
            <p className={styles.name}>{name}</p>
            {phone !== null && <p className={styles.small}>{phoneText(phone)}</p>}
          </div>
          {phone !== null && (
            <a className={styles.call} href={`tel:${phone}`} aria-label={`Llamar a ${name}`}>
              <Icon name="phone" />
            </a>
          )}
        </li>
      ))}
    </ul>
  )
}

interface DocumentGroupProps extends GroupsProps {
  loaded: Load<DocumentPage>
  more: More
}

function DocumentGroup(props: DocumentGroupProps) {
  const { criteria, categories, onChange, loaded } = props
  const [isFiltering, setFiltering] = useState(false)
  const total = loaded.status === 'ready' ? loaded.data.total : 0
  return (
    <section className={styles.group}>
      <div className={styles.header}>
        <h2>{total === 0 ? DOCUMENTS.title : countOf(total, DOCUMENTS)}</h2>
        <Button look="link" onClick={() => setFiltering(true)}>
          Filtrar
        </Button>
      </div>
      {hasFilter(criteria) && <ActiveFilter {...props} />}
      <Documents {...props} />
      {isFiltering && (
        <FilterDialog
          filter={criteria}
          categories={categories}
          onClose={() => setFiltering(false)}
          onApply={(filter) => {
            setFiltering(false)
            onChange(filter)
          }}
        />
      )}
    </section>
  )
}

function Documents({ criteria, categories, onChange, loaded, more }: DocumentGroupProps) {
  if (!asksForDocuments(criteria)) return <p>Escribe qué buscas, o elige un coche o un filtro.</p>
  return (
    <Loaded from={loaded}>
      {(page) =>
        page.total === 0 ? (
          <NoDocuments criteria={criteria} inside={page.inside_total} onChange={onChange} />
        ) : (
          <Growing page={page} more={more}>
            <DocumentList found={page.items} categories={namesIn(categories)} heading="h3" />
          </Growing>
        )
      }
    </Loaded>
  )
}

/** Si no han llegado o han fallado, se ve todo lo demás: solo faltan sus nombres. */
function namesIn(categories: Load<Category[]>): readonly Category[] {
  return categories.status === 'ready' ? categories.data : []
}

function ActiveFilter({ criteria, categories, onChange }: GroupsProps) {
  return (
    <div className={styles.chosen}>
      <p>Solo: {filterText(criteria, namesIn(categories))}</p>
      <IconButton
        icon="close"
        label="Quitar el filtro"
        onClick={() => onChange({ kind: null, categoryId: null })}
      />
    </div>
  )
}

/** «Manual, en Frenos, Discos y pastillas», o solo lo que se haya elegido. */
function filterText({ kind, categoryId }: Criteria, categories: readonly Category[]): string {
  const parts = [
    kind === null ? '' : DOCUMENT_KIND_NAMES[kind],
    categoryId === null ? '' : categoryPath(categoryId, categories),
  ]
  return parts.filter(Boolean).join(', en ')
}

interface NoDocumentsProps {
  criteria: Criteria
  /** Cuántos llevan las palabras dentro, si no se ha buscado ahí (SEA-R004). */
  inside: number | null
  onChange: (changes: Partial<Criteria>) => void
}

function NoDocuments({ criteria, inside, onChange }: NoDocumentsProps) {
  if (!inside) return <p>{emptyText(criteria)}</p>
  const isOne = inside === 1
  return (
    <div className={styles.notice}>
      <p>
        <strong>
          Ningún documento se llama así, pero {isOne ? '1 lo tiene' : `${inside} lo tienen`} dentro.
        </strong>
      </p>
      <Button onClick={() => onChange({ inText: true })}>
        {isOne ? 'Ver el documento' : `Ver los ${inside} documentos`}
      </Button>
    </div>
  )
}

function emptyText({ text, inText, vehicle, ...rest }: Criteria): string {
  if (text !== '') {
    return inText ? 'Ninguno con esas palabras.' : 'Ninguno con esas palabras, tampoco dentro.'
  }
  const isFiltered = rest.kind !== null || rest.categoryId !== null
  return vehicle && !isFiltered
    ? 'Aún no hay ninguno para este coche.'
    : 'Ninguno cumple el filtro.'
}
