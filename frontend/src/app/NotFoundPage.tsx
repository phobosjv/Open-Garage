import { ButtonLink } from '../components/Button'
import { Page } from '../components/Page'

export function NotFoundPage() {
  return (
    <Page title="Esta página no existe">
      <p>Puede que la dirección esté mal escrita.</p>
      <ButtonLink look="second" to="/">
        Ir al inicio
      </ButtonLink>
    </Page>
  )
}
