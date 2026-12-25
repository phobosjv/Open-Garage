import { Link } from 'react-router-dom'

import type { MatchResponse } from '../lib/api-types'
import type { Category } from '../lib/categories'
import { describeDocument, FIT_NAMES, viewerPath, type ViewerLocationState } from '../lib/documents'
import type { FoundDocument } from '../lib/search'
import styles from './DocumentList.module.css'

interface DocumentListProps {
  /** En el orden de la API: los que sirven para el coche por lo mismo vienen seguidos. */
  found: readonly FoundDocument[]
  categories: readonly Category[]
  /** El nivel de los títulos «De este coche», «De su modelo»... según dónde se ponga la lista. */
  heading: 'h2' | 'h3'
  /** Si salen de una búsqueda, cuál: el visor marcará lo que encontró. */
  searchId?: string
}

/** Los documentos encontrados. Si son para un coche, separados por lo que le sirven (SEA-R008). */
export function DocumentList(props: DocumentListProps) {
  const { found, categories, heading: Heading, searchId } = props
  return groupByFit(found).map(({ fit, items }) => (
    <section key={fit} className={styles.group}>
      {fit !== null && <Heading className={styles.heading}>{FIT_NAMES[fit]}</Heading>}
      <ul role="list" className={styles.list}>
        {items.map((one) => (
          // Con «Ver más», el teclado va al primero nuevo.
          <li key={one.id} tabIndex={-1}>
            <Link to={`/documentos/${one.id}`} className={styles.link}>
              <p className={styles.title}>{one.document.title}</p>
              <p className={styles.kind}>{describeDocument(one.document, categories)}</p>
            </Link>
            {one.matches.map((match, index) => (
              <Match
                key={index}
                match={match}
                path={viewerPath(one.document)}
                searchId={searchId}
              />
            ))}
          </li>
        ))}
      </ul>
    </section>
  ))
}

type Group = Pick<FoundDocument, 'fit'> & { items: FoundDocument[] }

function groupByFit(found: readonly FoundDocument[]): Group[] {
  const groups: Group[] = []
  for (const one of found) {
    const last = groups.at(-1)
    if (last && last.fit === one.fit) last.items.push(one)
    else groups.push({ fit: one.fit, items: [one] })
  }
  return groups
}

interface MatchProps {
  match: MatchResponse
  /** El visor, si el documento se ve en él. */
  path: string | null
  searchId?: string
}

/** Un trozo de lo encontrado. Si se sabe en qué página está, el visor se abre por ella. */
function Match({ match, path, searchId }: MatchProps) {
  const { page } = match
  if (path === null || page === null) {
    return (
      <div className={styles.match}>
        <MatchText match={match} />
      </div>
    )
  }
  const state: ViewerLocationState = { page, searchId }
  return (
    <Link to={path} state={state} className={styles.match}>
      <MatchText match={match} />
    </Link>
  )
}

/** Con las palabras marcadas. Es texto del documento, nunca código (WEB-R004). */
function MatchText({ match: { source, page, fragments } }: Pick<MatchProps, 'match'>) {
  return (
    <>
      {page !== null && (
        <span className={styles.page}>
          pág. <b>{page}</b>
        </span>
      )}
      <span className={styles.text}>
        {source === 'annotation' && <span className={styles.source}>Anotación: </span>}
        {fragments.map(({ text, is_match }, index) =>
          is_match ? <mark key={index}>{text}</mark> : <span key={index}>{text}</span>,
        )}
      </span>
    </>
  )
}
