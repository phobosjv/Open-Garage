import { createContext, useContext, useEffect, useRef, type ReactNode } from 'react'

import type { ApiError } from '../lib/api'
import { useSending } from '../lib/use-sending'
import { ErrorNotice } from './ErrorNotice'
import styles from './Form.module.css'

interface FormProps {
  /** Los campos que hay, con el nombre que usa la API. El fallo de uno sale junto a él. */
  fields: readonly string[]
  onSubmit: () => Promise<void>
  /** Qué se puede hacer ante un fallo que no es de un campo. */
  errorHelp?: (error: ApiError) => ReactNode
  /** Recibe si se está enviando, para que el botón no se pulse dos veces. */
  children: (isSending: boolean) => ReactNode
}

const FormError = createContext<ApiError | null>(null)

/** El mensaje para ese campo, o `null` si no es el que ha fallado. */
export function useFieldError(name: string): string | null {
  const error = useContext(FormError)
  return error?.fields.includes(name) ? error.message : null
}

export function Form({ fields, onSubmit, errorHelp, children }: FormProps) {
  const form = useRef<HTMLFormElement>(null)
  const { isSending, error, send } = useSending()
  const hasOwnField = error?.fields.some((field) => fields.includes(field))

  useEffect(() => {
    form.current
      ?.querySelector<HTMLElement>('[aria-invalid="true"], [data-invalid="true"]')
      ?.focus()
  }, [error])

  return (
    <FormError.Provider value={error}>
      <form
        ref={form}
        className={styles.form}
        onSubmit={(event) => {
          event.preventDefault()
          void send(onSubmit)
        }}
      >
        {error && !hasOwnField && <ErrorNotice error={error}>{errorHelp?.(error)}</ErrorNotice>}
        {children(isSending)}
      </form>
    </FormError.Provider>
  )
}
