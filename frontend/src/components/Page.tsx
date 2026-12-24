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
  /** Para la ficha de un coche: pone el título dentro del contenido, en su etiqueta de llavero. */
  hero?: (heading: ReactNode) => ReactNode
  children: ReactNode
}

export function Page({ title, tabTitle = title, parent, actions, hero, children }: PageProps) {
  const ref = useHeading(tabTitle)
  const heading = (
    <h1 ref={ref} tabIndex={-1} className={styles.title}>
      {hero ? <KeyTag size="big">{title}</KeyTag> : title}
    </h1>
  )

  return (
    <>
      <header className={styles.bar}>
        {parent !== undefined && <BackButton parent={parent} />}
        {hero ? <span className={styles.title} /> : heading}
        {actions}
      </header>
      <main className={styles.content}>
        {hero?.(heading)}
        {children}
      </main>
    </>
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
