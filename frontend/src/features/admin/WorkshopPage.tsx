import { useCallback, useState } from 'react'
import { useParams } from 'react-router-dom'

import { Button } from '../../components/Button'
import { DoneNotice, Notice } from '../../components/DoneNotice'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import type { WorkshopChangeRequest } from '../../lib/api-types'
import { dayOf } from '../../lib/dates'
import { useOwnWorkshopId, useSession } from '../../lib/session'
import { useLoad } from '../../lib/use-load'
import { useSending } from '../../lib/use-sending'
import { workshopsApi, type Workshop } from '../../lib/workshops'
import { Owners } from './Owners'
import { WorkshopMenu } from './WorkshopMenu'

const PARENT = '/administracion/talleres'

/** Su nombre, su estado y sus responsables. Lo que guarda no se ve, ni cuánto es (ADM-R003). */
export function WorkshopPage() {
  const { id = '' } = useParams()
  const { loaded, setData } = useLoad(
    useCallback((signal: AbortSignal) => workshopsApi.get(id, signal), [id]),
  )
  if (loaded.status === 'ready') return <WorkshopSheet workshop={loaded.data} onChange={setData} />
  return (
    <Page title="Taller" parent={PARENT}>
      <Loaded from={loaded}>{() => null}</Loaded>
    </Page>
  )
}

interface WorkshopSheetProps {
  workshop: Workshop
  onChange: (workshop: Workshop) => void
}

function WorkshopSheet({ workshop, onChange }: WorkshopSheetProps) {
  const isOwn = useOwnWorkshopId() === workshop.id
  const { noteWorkshopName } = useSession().actions
  const [done, setDone] = useState<Done | null>(null)
  const change = async (changes: WorkshopChangeRequest, what: Done) => {
    const changed = await workshopsApi.change(workshop.id, changes)
    if (isOwn) noteWorkshopName(changed.name)
    onChange(changed)
    setDone(what)
  }
  return (
    <Page
      title={workshop.name}
      tabTitle="Taller"
      parent={PARENT}
      actions={
        <WorkshopMenu
          workshop={workshop}
          isOwn={isOwn}
          onRename={(name) => change({ name }, 'renamed')}
          onDeactivate={() => change({ is_active: false }, 'deactivated')}
        />
      }
    >
      <StateNotice
        isActive={workshop.is_active}
        done={done}
        onReactivate={() => change({ is_active: true }, 'reactivated')}
      />
      <p>
        {isOwn ? 'Es el tuyo. ' : ''}Existe desde el {dayOf(workshop.created_at)}.
      </p>
      <Owners workshop={workshop} />
    </Page>
  )
}

type Done = 'renamed' | 'deactivated' | 'reactivated'

const DONE_TEXTS: Record<Done, string> = {
  renamed: 'Nombre cambiado.',
  deactivated: 'Taller desactivado. Ya no puede entrar nadie de él, y todo lo suyo sigue guardado.',
  reactivated: 'El taller vuelve a estar activo. Su gente entra con la contraseña de siempre.',
}

interface StateNoticeProps {
  isActive: boolean
  done: Done | null
  onReactivate: () => Promise<void>
}

/** Lo que se acaba de hacer, o que está desactivado. */
function StateNotice({ isActive, done, onReactivate }: StateNoticeProps) {
  const { isSending, error, send } = useSending()
  const reactivate = !isActive && (
    <Button look="action" disabled={isSending} onClick={() => void send(onReactivate)}>
      Reactivar
    </Button>
  )
  return (
    <>
      {error && <ErrorNotice error={error} />}
      {done && (
        <DoneNotice key={done}>
          <p>{DONE_TEXTS[done]}</p>
          {reactivate}
        </DoneNotice>
      )}
      {!done && !isActive && (
        <Notice>
          <p>Este taller está desactivado: no puede entrar nadie de él.</p>
          {reactivate}
        </Notice>
      )}
    </>
  )
}
