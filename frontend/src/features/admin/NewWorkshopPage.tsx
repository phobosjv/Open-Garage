import { useState } from 'react'

import { Button, ButtonLink } from '../../components/Button'
import { DoneNotice } from '../../components/DoneNotice'
import { TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import { InvitationCard } from '../../components/Invitation'
import { Page } from '../../components/Page'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import type { NewWorkshopResponse } from '../../lib/api-types'
import { bindTo, type BoundField } from '../../lib/form-values'
import { creationError, invitationFor } from '../../lib/invitations'
import { useGoBack } from '../../lib/navigation'
import { workshopsApi } from '../../lib/workshops'

const WORKSHOPS_PATH = '/administracion/talleres'
const EMPTY = { name: '', owner_username: '' }

export function NewWorkshopPage() {
  // Solo aquí: al salir de la pantalla no queda nada de la contraseña (ADM-R001).
  const [created, setCreated] = useState<NewWorkshopResponse | null>(null)
  return (
    <Page title={created ? 'Taller creado' : 'Crear taller'} parent={WORKSHOPS_PATH}>
      {created ? <WorkshopCreated {...created} /> : <NewWorkshopForm onCreated={setCreated} />}
    </Page>
  )
}

function WorkshopCreated({ workshop, owner, ...password }: NewWorkshopResponse) {
  const goBack = useGoBack(WORKSHOPS_PATH)
  return (
    <>
      <DoneNotice>
        <p>
          «{workshop.name}» ya está creado, con {owner.username} de responsable.
        </p>
      </DoneNotice>
      <InvitationCard invitation={invitationFor(owner.username, password)} />
      <Button look="link" onClick={goBack}>
        Ver los talleres
      </Button>
    </>
  )
}

function NewWorkshopForm({ onCreated }: { onCreated: (created: NewWorkshopResponse) => void }) {
  const [draft, setDraft] = useState(EMPTY)
  const bind = bindTo(draft, (part) => setDraft({ ...draft, ...part }))
  const create = async () => {
    try {
      onCreated(await workshopsApi.create(draft))
    } catch (cause) {
      throw creationError(cause)
    }
  }
  return (
    <>
      <Form
        fields={Object.keys(EMPTY)}
        onSubmit={create}
        errorHelp={({ code }) =>
          code === 'no_connection' && <ButtonLink to={WORKSHOPS_PATH}>Ver los talleres</ButtonLink>
        }
      >
        {(isSending) => (
          <>
            <TextField label="Nombre del taller" {...bind('name')} autoComplete="off" required />
            <OwnerField {...bind('owner_username')} />
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Creando…' : 'Crear taller'}
            </Button>
          </>
        )}
      </Form>
      <UnsavedChanges hasChanges={() => Object.values(draft).some((text) => text !== '')} />
    </>
  )
}

function OwnerField(field: BoundField) {
  return (
    <TextField
      {...field}
      label="Usuario de su responsable"
      hint="Con el que entrará. De 3 a 32 letras sin tilde ni ñ, números, puntos o guiones."
      autoCapitalize="none"
      autoComplete="off"
      autoCorrect="off"
      spellCheck={false}
      required
    />
  )
}
