import { useLocation, useNavigate } from 'react-router-dom'

/** Se indica al llegar desde la pantalla de entrar: detrás de esta no hay ninguna otra de la web. */
export const AS_FIRST_PAGE = { isFirstPage: true }

/** Vuelve a la pantalla anterior. Si no la hay, porque se llegó por la dirección, va a `parent`. */
export function useGoBack(parent: string): () => void {
  const navigate = useNavigate()
  const { key, state } = useLocation() as { key: string; state: { isFirstPage?: true } | null }
  const isFirstPage = key === 'default' || state?.isFirstPage === true
  return () => {
    if (isFirstPage) navigate(parent, { replace: true })
    else navigate(-1)
  }
}
