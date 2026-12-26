import { useCallback } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'

/** Se indica al llegar sin dejar nada atrás, como desde la pantalla de entrar: no hay a dónde volver. */
export const AS_FIRST_PAGE = { isFirstPage: true }

function useIsFirstPage(): boolean {
  const { key, state } = useLocation() as { key: string; state: { isFirstPage?: true } | null }
  return key === 'default' || state?.isFirstPage === true
}

/** Vuelve a la pantalla anterior. Si no la hay, porque se llegó por la dirección, va a `parent`. */
export function useGoBack(parent: string): () => void {
  const navigate = useNavigate()
  const isFirstPage = useIsFirstPage()
  return () => {
    if (isFirstPage) navigate(parent, { replace: true, state: AS_FIRST_PAGE })
    else navigate(-1)
  }
}

/** Apunta algo en esta entrada del historial, sin moverse de ella: sigue ahí al recargar la página. */
export function useNoteInHistory(): (changes: Readonly<Record<string, unknown>>) => void {
  const navigate = useNavigate()
  const { pathname, state } = useLocation() as { pathname: string; state: object | null }
  const isFirstPage = useIsFirstPage()
  return useCallback(
    (changes) => {
      const next = { ...state, ...changes, ...(isFirstPage && AS_FIRST_PAGE) }
      navigate(pathname, { replace: true, state: next })
    },
    [navigate, pathname, state, isFirstPage],
  )
}
