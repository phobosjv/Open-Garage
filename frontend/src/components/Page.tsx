import { useEffect, useRef, type ReactNode } from 'react'
import { useLocation } from 'react-router-dom'

import { tabTitleOf } from '../lib/app-name'
import { useGoBack } from '../lib/navigation'
import { IconButton } from './Button'
import { KeyTag } from './KeyTag'
import styles from './Page.module.css'

interface PageProps {
  title: string
  /** El de la pestaña, si el otro lleva algún dato: quedaría en el historial (WEB-R002). */
  tabTitle?: string
  /** A dónde vuelve si se ha llegado por la dirección. Sin ella no hay botón de volver. */
  parent?: string
  /** Lo que va a la derecha del título. */
  actions?: ReactNode
  /** Pone el título dentro del contenido, en grande, para acompañarlo de algo. */
  hero?: (heading: ReactNode) => ReactNode
  /** Si el título es el alias de un coche: en `hero`, va en su etiqueta de llavero. */
  isAlias?: boolean
  /** Lo que está siempre a mano, abajo. */
  footer?: ReactNode
  children: ReactNode
}

export function Page(props: PageProps) {
  const { title, tabTitle = title, parent, actions, hero, isAlias, footer, children } = props
  const ref = useHeading(tabTitle)
  const heading = (
    <h1 ref={ref} tabIndex={-1} className={hero ? `${styles.title} ${styles.big}` : styles.title}>
      {isAlias ? <KeyTag size="big">{title}</KeyTag> : title}
    </h1>
  )

  return (
    <div className={styles.page}>
      <header className={styles.bar}>
        {parent !== undefined && <BackButton parent={parent} />}
        {hero ? <span className={styles.title} /> : heading}
        {actions}
      </header>
      <main className={styles.content}>
        {hero?.(heading)}
        {children}
      </main>
      {footer && (
        <div className={styles.footer}>
          <div>{footer}</div>
        </div>
      )}
    </div>
  )
}

/** Al cambiar de pantalla no hay carga que avise a un lector de pantalla: se le lleva al título. */
function useHeading(tabTitle: string) {
  const heading = useRef<HTMLHeadingElement>(null)
  const isFirstPage = useLocation().key === 'default'

  useEffect(() => {
    document.title = tabTitleOf(tabTitle)
  }, [tabTitle])

  useEffect(() => {
    if (isFirstPage) return
    window.scrollTo(0, 0)
    heading.current?.focus()
  }, [isFirstPage])

  return heading
}

function BackButton({ parent }: { parent: string }) {
  return <IconButton icon="back" label="Volver" onClick={useGoBack(parent)} />
}
