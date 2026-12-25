import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import type { DocumentResponse, MatchResponse } from '../lib/api-types'
import type { Category } from '../lib/categories'
import { describeDocument, FIT_NAMES, viewerPath, type ViewerLocationState } from '../lib/documents'
import type { FoundDocument } from '../lib/search'
import styles from './DocumentList.module.css'
import { MatchText } from './MatchText'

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
      <DocumentItems>
        {items.map((one) => (
          <DocumentItem key={one.id} document={one.document} categories={categories}>
            {one.matches.map((match, index) => (
              <Match
                key={index}
                match={match}
                path={viewerPath(one.document)}
                searchId={searchId}
              />
            ))}
          </DocumentItem>
        ))}
      </DocumentItems>
    </section>
  ))
}

/** Una lista de documentos, hecha con `DocumentItem`. */
export function DocumentItems({ children }: { children: ReactNode }) {
  return (
    <ul role="list" className={styles.list}>
      {children}
    </ul>
  )
}

interface DocumentItemProps {
  document: DocumentResponse
  categories: readonly Category[]
  /** Lo que va debajo de su título. */
  children?: ReactNode
}

export function DocumentItem({ document, categories, children }: DocumentItemProps) {
  return (
    // Con «Ver más», el teclado va al primero nuevo.
    <li tabIndex={-1}>
      <Link to={`/documentos/${document.id}`} className={styles.link}>
        <p className={styles.title}>{document.title}</p>
        <p className={styles.kind}>{describeDocument(document, categories)}</p>
      </Link>
      {children}
    </li>
  )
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
  if (path === null || page === null) return <MatchText match={match} />
  const state: ViewerLocationState = { page, searchId }
  return <MatchText match={match} to={path} state={state} />
}
