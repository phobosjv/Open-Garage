import { useEffect, useId, useRef, useState } from 'react'

import { asksForDocuments, NOTHING, type Criteria } from '../lib/search'
import { useStartSearch } from '../lib/search-memory'
import { IconButton } from './Button'
import styles from './SearchBox.module.css'

interface SearchBoxProps {
  /** Qué se busca. Se lee mientras está vacía, y es el nombre que anuncia un lector de pantalla. */
  label: string
  text: string
  onChange: (text: string) => void
  /** Al pulsar la lupa o la tecla de buscar, no con cada letra. */
  onSearch: () => void
  error?: string | null
}

/**
 * Lo que se escribe puede ser una matrícula o el nombre de un cliente: el navegador no debe apuntarlo
 * en sus sugerencias ni mandarlo a un corrector (SEA-R006).
 */
const INPUT = {
  type: 'search',
  enterKeyHint: 'search',
  maxLength: 200,
  autoComplete: 'off',
  autoCorrect: 'off',
  autoCapitalize: 'none',
  spellCheck: false,
} as const

export function SearchBox({ label, text, onChange, onSearch, error = null }: SearchBoxProps) {
  const input = useRef<HTMLInputElement>(null)
  const errorId = useId()
  useEffect(() => {
    if (error !== null) input.current?.focus()
  }, [error])
  const clear = () => {
    onChange('')
    input.current?.focus()
  }

  return (
    <form
      role="search"
      onSubmit={(event) => {
        event.preventDefault()
        onSearch()
      }}
    >
      <div className={error === null ? styles.box : `${styles.box} ${styles.wrong}`}>
        <IconButton icon="search" label="Buscar" type="submit" />
        <input
          ref={input}
          {...INPUT}
          aria-label={label}
          aria-invalid={error !== null}
          aria-describedby={errorId}
          placeholder={label}
          value={text}
          onChange={(event) => onChange(event.target.value)}
        />
        {text !== '' && <IconButton icon="close" label="Borrar lo escrito" onClick={clear} />}
      </div>
      <p id={errorId} className={styles.error}>
        {error}
      </p>
    </form>
  )
}

interface StartSearchProps {
  label: string
  /** Si se busca para un coche, ya elegido. */
  vehicle?: Criteria['vehicle']
}

/** La caja fuera de la pantalla de buscar: al usarla, lleva allí. */
export function StartSearch({ label, vehicle = null }: StartSearchProps) {
  const [text, setText] = useState('')
  const start = useStartSearch()
  const criteria = { ...NOTHING, text: text.trim(), vehicle }
  return (
    <SearchBox
      label={label}
      text={text}
      onChange={setText}
      onSearch={() => {
        if (asksForDocuments(criteria)) start(criteria)
      }}
    />
  )
}
