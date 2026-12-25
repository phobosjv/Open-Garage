import { useState, type FormEvent } from 'react'

import { IconButton } from '../../components/Button'
import { ZOOM_STEP, type Zoomable } from './gestures'
import styles from './viewer.module.css'

interface ZoomButtonsProps {
  /** `null` mientras no haya nada que ampliar. */
  target: Zoomable | null
}

interface PageBarProps extends ZoomButtonsProps {
  page: number
  /** Cuántas hay. `null` si aún no se sabe. */
  pages: number | null
  onGo: (page: number) => void
}

/** En qué página se está, con un botón a cada lado para reducir y ampliar. */
export function PageBar({ target, page, pages, onGo }: PageBarProps) {
  return (
    <>
      <ZoomOut target={target} />
      {pages !== null && <PageNumber page={page} pages={pages} onGo={onGo} />}
      <ZoomIn target={target} />
    </>
  )
}

export function ZoomOut({ target }: ZoomButtonsProps) {
  const zoom = () => target?.zoomBy(1 / ZOOM_STEP)
  return <IconButton icon="minus" label="Reducir" disabled={!target} onClick={zoom} />
}

export function ZoomIn({ target }: ZoomButtonsProps) {
  const zoom = () => target?.zoomBy(ZOOM_STEP)
  return <IconButton icon="plus" label="Ampliar" disabled={!target} onClick={zoom} />
}

interface PageNumberProps {
  page: number
  pages: number
  onGo: (page: number) => void
}

/** Se escribe a cuál ir. En un móvil no todos los teclados tienen «Ir»: también vale salir del campo. */
function PageNumber({ page, pages, onGo }: PageNumberProps) {
  const [typed, setTyped] = useState<string | null>(null)
  const finish = () => {
    const wanted = Number.parseInt(typed ?? '', 10)
    setTyped(null)
    if (Number.isInteger(wanted) && wanted !== page) onGo(wanted)
  }
  const submit = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault()
    event.currentTarget.querySelector('input')?.blur()
  }
  return (
    <form onSubmit={submit}>
      <label className={styles.number}>
        <span className={styles.hidden}>Página</span>
        <input
          value={typed ?? page}
          size={String(pages).length}
          inputMode="numeric"
          enterKeyHint="go"
          autoComplete="off"
          onFocus={({ target }) => target.select()}
          onChange={({ target }) => setTyped(target.value.replace(/\D/g, ''))}
          onBlur={finish}
        />
        de {pages}
      </label>
      <p role="status" className={styles.hidden}>
        Página {page} de {pages}
      </p>
    </form>
  )
}
