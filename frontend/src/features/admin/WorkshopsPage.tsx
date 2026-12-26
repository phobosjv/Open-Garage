import { ButtonLink } from '../../components/Button'
import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { Row, Rows } from '../../components/Rows'
import { useOwnWorkshopId } from '../../lib/session'
import { usePages } from '../../lib/use-pages'
import { workshopsApi, type Workshop } from '../../lib/workshops'

const PAGE_SIZE = 50

const loadWorkshops = (offset: number, signal?: AbortSignal) =>
  workshopsApi.list({ limit: PAGE_SIZE, offset }, signal)

export function WorkshopsPage() {
  const { loaded, more } = usePages(loadWorkshops)
  const ownId = useOwnWorkshopId()
  return (
    <Page
      title="Talleres"
      parent="/administracion"
      footer={
        <ButtonLink look="main" to="/administracion/talleres/nuevo">
          Crear taller
        </ButtonLink>
      }
    >
      <Loaded from={loaded}>
        {(page) => (
          <Growing page={page} more={more}>
            <Rows>
              {page.items.map((workshop) => (
                <Row
                  key={workshop.id}
                  to={`/administracion/talleres/${workshop.id}`}
                  title={workshop.name}
                  note={noteOf(workshop, ownId)}
                />
              ))}
            </Rows>
          </Growing>
        )}
      </Loaded>
    </Page>
  )
}

function noteOf({ id, is_active }: Workshop, ownId: string | null): string | undefined {
  if (id === ownId) return 'El tuyo'
  return is_active ? undefined : 'Desactivado'
}
