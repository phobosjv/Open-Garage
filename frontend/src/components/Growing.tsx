import type { ReactNode } from 'react'

import type { ApiError } from '../lib/api'
import { useGrowingList } from '../lib/use-growing-list'
import type { Page } from '../lib/use-pages'
import { Button } from './Button'
import { ErrorNotice } from './ErrorNotice'
import styles from './Growing.module.css'

/** Cómo se traen los siguientes. Es lo que da `usePages`. */
export interface More {
  isLoading: boolean
  error: ApiError | null
  load: () => Promise<void>
}

interface GrowingProps {
  page: Page<unknown>
  more: More
  label?: string
  children: ReactNode
}

/** Una lista y, si faltan por ver, el botón que los trae (API-R004). */
export function Growing({ page, more, label = 'Ver más', children }: GrowingProps) {
  const { items, total } = page
  const box = useGrowingList(items.length)
  return (
    <>
      <div ref={box} className={styles.list}>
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
