import { createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'

import { toApiError, type ApiError } from '../lib/api'
import { ErrorNotice } from './ErrorNotice'
import styles from './Form.module.css'

interface FormProps {
  /** Los campos que hay, con el nombre que usa la API. El fallo de uno sale junto a él. */
  fields: readonly string[]
  onSubmit: () => Promise<void>
  /** Recibe si se está enviando, para que el botón no se pulse dos veces. */
  children: (isSending: boolean) => ReactNode
}

const FormError = createContext<ApiError | null>(null)

/** El mensaje para ese campo, o `null` si no es el que ha fallado. */
export function useFieldError(name: string): string | null {
  const error = useContext(FormError)
  return error?.fields.includes(name) ? error.message : null
}

export function Form({ fields, onSubmit, children }: FormProps) {
  const form = useRef<HTMLFormElement>(null)
  const { isSending, error, send } = useSending(onSubmit)
  const hasOwnField = error?.fields.some((field) => fields.includes(field))

  useEffect(() => {
    form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus()
  }, [error])

  return (
    <FormError.Provider value={error}>
      <form
        ref={form}
        className={styles.form}
        onSubmit={(event) => {
          event.preventDefault()
          void send()
        }}
      >
        {error && !hasOwnField && <ErrorNotice error={error} />}
        {children(isSending)}
      </form>
    </FormError.Provider>
  )
}

function useSending(action: () => Promise<void>) {
  const [isSending, setSending] = useState(false)
  const [error, setError] = useState<ApiError | null>(null)

  const send = async () => {
    if (isSending) return
    setSending(true)
    setError(null)
    try {
      await action()
    } catch (cause) {
      const failure = toApiError(cause)
      // De una sesión terminada ya avisa la ventana para volver a entrar.
      if (failure.code !== 'unauthenticated') setError(failure)
    } finally {
      setSending(false)
    }
  }
  return { isSending, error, send }
}
