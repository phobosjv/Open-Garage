import { useEffect, useRef, type ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

import { IconButton } from './Button'
import styles from './Page.module.css'

interface PageProps {
  title: string
  /** El de la pestaña, si el otro lleva algún dato: quedaría en el historial (WEB-R002). */
  tabTitle?: string
  /** A dónde vuelve si se ha llegado por la dirección. Sin ella no hay botón de volver. */
  parent?: string
  /** Lo que va a la derecha del título. */
  actions?: ReactNode
  children: ReactNode
}

export function Page({ title, tabTitle = title, parent, actions, children }: PageProps) {
  const heading = useHeading(tabTitle)
  const goBack = useGoBack(parent)

  return (
    <>
      <header className={styles.bar}>
        {goBack && <IconButton icon="back" label="Volver" onClick={goBack} />}
        <h1 ref={heading} tabIndex={-1} className={styles.title}>
          {title}
        </h1>
        {actions}
      </header>
      <main className={styles.content}>{children}</main>
    </>
  )
}

/** Al cambiar de pantalla no hay carga que avise a un lector de pantalla: se le lleva al título. */
function useHeading(tabTitle: string) {
  const heading = useRef<HTMLHeadingElement>(null)
  const isFirstPage = useLocation().key === 'default'

  useEffect(() => {
    document.title = tabTitle === 'Taller Docs' ? tabTitle : `${tabTitle} - Taller Docs`
  }, [tabTitle])

  useEffect(() => {
    if (isFirstPage) return
    window.scrollTo(0, 0)
    heading.current?.focus()
  }, [isFirstPage])

  return heading
}

function useGoBack(parent: string | undefined) {
  const navigate = useNavigate()
  const isFirstPage = useLocation().key === 'default'
  if (parent === undefined) return null
  return () => {
    if (isFirstPage) navigate(parent, { replace: true })
    else navigate(-1)
  }
}
