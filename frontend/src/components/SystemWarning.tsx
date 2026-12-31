import { useRole } from '../lib/session'
import { moreText, problemsOf, systemApi } from '../lib/system'
import { useLoad } from '../lib/use-load'
import { ButtonLink } from './Button'
import { Notice } from './DoneNotice'

const lookStatus = (signal: AbortSignal) => systemApi.status(signal)

interface SystemWarningProps {
  /** La de esta web, para compararla con la del servidor (SYS-R006). */
  webVersion: string
}

/** En el inicio de quien administra, si algo va mal (SYS-R001, SYS-R007). A los demás, nada. */
export function SystemWarning({ webVersion }: SystemWarningProps) {
  return useRole() === 'admin' ? <AdminWarning webVersion={webVersion} /> : null
}

/** Lo primero que va mal y cuántas cosas más, con el camino a «Estado del sistema». */
function AdminWarning({ webVersion }: SystemWarningProps) {
  const { loaded } = useLoad(lookStatus)
  // Si no se ha podido mirar, nada: el inicio es el de su taller, y el estado ya lo dirá (AC-202).
  if (loaded.status !== 'ready') return null
  const problems = problemsOf(loaded.data, webVersion)
  if (problems.length === 0) return null
  const text = [problems[0], moreText(problems.length - 1)].filter(Boolean).join(' ')
  return (
    <div role="alert">
      <Notice>
        <p>{text}</p>
        <ButtonLink look="action" to="/administracion/estado">
          Ver el estado del sistema
        </ButtonLink>
      </Notice>
    </div>
  )
}
