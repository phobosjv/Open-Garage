import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import type { MatchResponse } from '../lib/api-types'
import styles from './MatchText.module.css'

interface MatchTextProps {
  match: MatchResponse
  /** A dónde lleva, si lleva a otra pantalla. Sin `to` ni `onClick`, solo se lee. */
  to?: string
  /** Lo que necesita saber la otra pantalla y no debe ir en la dirección (WEB-R002). */
  state?: unknown
  onClick?: () => void
  /** Es el último que se ha elegido de la lista. Si está en una ventana, se abre por él. */
  isLast?: boolean
}

/** Un trozo de lo encontrado, con su página y las palabras marcadas. */
export function MatchText({ match, to, state, onClick, isLast = false }: MatchTextProps) {
  const content = <Content match={match} />
  if (onClick) {
    const last = isLast ? { 'aria-current': true, 'data-first': true } : {}
    return (
      <button type="button" className={styles.match} onClick={onClick} {...last}>
        {content}
      </button>
    )
  }
  if (to === undefined) return <div className={styles.match}>{content}</div>
  return (
    <Link to={to} state={state} className={styles.match}>
      {content}
    </Link>
  )
}

/** Es texto del documento, nunca código (WEB-R004). */
function Content({ match: { source, page, fragments } }: Pick<MatchTextProps, 'match'>): ReactNode {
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
