import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { Row, Rows } from '../../components/Rows'
import { actionText, adminActionsApi, byText } from '../../lib/admin-actions'
import { usePages } from '../../lib/use-pages'

const PAGE_SIZE = 20

const loadActions = (offset: number, signal?: AbortSignal) =>
  adminActionsApi.list({ limit: PAGE_SIZE, offset }, signal)

/**
 * Lo que se ha hecho en la administración: qué, sobre qué, quién y cuándo (SYS-R008). Solo se lee:
 * no hay nada que pulsar en cada línea (SYS-R009).
 */
export function AdminLogPage() {
  const { loaded, more } = usePages(loadActions)
  return (
    <Page title="Registro de administración" parent="/administracion">
      <Loaded from={loaded}>
        {(page) =>
          page.total === 0 ? (
            <p>Todavía no hay nada en el registro.</p>
          ) : (
            <Growing page={page} more={more}>
              <Rows>
                {page.items.map((action) => (
                  <Row key={action.id} title={actionText(action)} note={byText(action)} />
                ))}
              </Rows>
            </Growing>
          )
        }
      </Loaded>
    </Page>
  )
}
