import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { useLocation, useNavigationType } from 'react-router-dom'

import { Page } from '../../components/Page'
import { SearchBox } from '../../components/SearchBox'
import { loadCategories } from '../../lib/categories'
import type { Criteria } from '../../lib/search'
import { useSearchRun, type SearchLocationState, type SearchRun } from '../../lib/search-memory'
import { useLoad } from '../../lib/use-load'
import { ResultGroups } from './Results'
import { SearchOptions } from './SearchOptions'
import styles from './search.module.css'
import { useResults } from './use-results'

/** Cada entrada del historial tiene su búsqueda: al volver a una, se encuentra la que era. */
export function SearchPage() {
  const { key, state } = useLocation() as { key: string; state: SearchLocationState | null }
  const id = state?.searchId ?? key
  return <Search key={id} id={id} />
}

function Search({ id }: { id: string }) {
  const { run, launch } = useSearchRun(id)
  const { criteria } = run
  const [text, setText] = useState(criteria.text)
  const results = useResults(run)
  const { loaded: categories } = useLoad(loadCategories, run.categories)
  useScrollMemory(run)

  // Lo escrito cuenta aunque se toque otra cosa en vez de la lupa.
  const change = (changes: Partial<Criteria>) =>
    launch({ ...criteria, text: text.trim(), ...changes })
  const textError = textErrorOf(results.documents.loaded)

  return (
    <Page title="Buscar" parent="/">
      <SearchBox
        label="Buscar documentos o coches"
        text={text}
        onChange={setText}
        onSearch={() => change({})}
        error={textError}
      />
      <SearchOptions criteria={criteria} onChange={change} />
      <ResultsRegion run={run}>
        {textError === null && (
          <ResultGroups
            searchId={id}
            criteria={criteria}
            results={results}
            categories={categories}
            onChange={change}
          />
        )}
      </ResultsRegion>
    </Page>
  )
}

/** Lo que el servidor dice de lo escrito va junto a la caja, y no una vez en cada grupo. */
function textErrorOf(documents: ReturnType<typeof useResults>['documents']['loaded']) {
  if (documents.status !== 'failed') return null
  return documents.error.fields.includes('text') ? documents.error.message : null
}

/**
 * Al buscar, el teclado pasa a los resultados si estaba en la caja, para que en un móvil no los tape, o
 * si lo que se ha tocado ya no está.
 */
function ResultsRegion({ run, children }: { run: SearchRun; children: ReactNode }) {
  const region = useRef<HTMLDivElement>(null)
  const last = useRef(run)
  useEffect(() => {
    // Al abrir la pantalla va al título, como en todas.
    if (last.current === run) return
    last.current = run
    const { activeElement } = document
    if (activeElement === document.body || activeElement?.matches('input[type="search"]')) {
      region.current?.focus({ preventScroll: true })
    }
  }, [run])
  return (
    <div ref={region} className={styles.region} role="region" aria-label="Resultados" tabIndex={-1}>
      {children}
    </div>
  )
}

/**
 * Al volver, la altura a la que se estaba (AC-014). Va después de que `Page` suba arriba del todo, pero
 * antes de que se vea: si no, la pantalla daría un salto.
 */
function useScrollMemory(run: SearchRun) {
  const isBack = useNavigationType() === 'POP'
  const start = useRef(isBack ? run.scroll : 0)
  useLayoutEffect(() => {
    if (start.current > 0) window.scrollTo(0, start.current)
  }, [])
  // Antes de que el navegador dibuje la pantalla siguiente, que puede ser más corta.
  useLayoutEffect(
    () => () => {
      run.scroll = window.scrollY
    },
    [run],
  )
}
