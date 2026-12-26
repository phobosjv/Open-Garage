import { useState } from 'react'

import { Button, ButtonLink } from '../../components/Button'
import { ChoiceField } from '../../components/ChoiceField'
import { DoneNotice } from '../../components/DoneNotice'
import { Form } from '../../components/Form'
import { InvitationCard } from '../../components/Invitation'
import { Page } from '../../components/Page'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import { UsernameField } from '../../components/UsernameField'
import { accountsApi } from '../../lib/accounts'
import type { ApiError } from '../../lib/api'
import type { NewAccountRequest, NewAccountResponse } from '../../lib/api-types'
import { bindTo } from '../../lib/form-values'
import { creationError, invitationFor } from '../../lib/invitations'
import { useGoBack } from '../../lib/navigation'

const ACCOUNTS_PATH = '/cuentas'
const EMPTY: NewAccountRequest = { username: '', role: 'user' }

const ROLES: Record<NewAccountRequest['role'], { name: string; hint: string }> = {
  user: {
    name: 'Usar el taller',
    hint: 'Ver, añadir y corregir los coches y los documentos.',
  },
  owner: {
    name: 'Ser responsable',
    hint: 'Además, llevar las cuentas, compartir documentos con otros talleres y eliminar para siempre.',
  },
}

export function NewAccountPage() {
  // Solo aquí: al salir de la pantalla no queda nada de la contraseña (ADM-R001).
  const [created, setCreated] = useState<NewAccountResponse | null>(null)
  return (
    <Page title={created ? 'Cuenta creada' : 'Añadir cuenta'} parent={ACCOUNTS_PATH}>
      {created ? <AccountCreated {...created} /> : <NewAccountForm onCreated={setCreated} />}
    </Page>
  )
}

function AccountCreated({ account: { username, role }, ...password }: NewAccountResponse) {
  const goBack = useGoBack(ACCOUNTS_PATH)
  return (
    <>
      <DoneNotice>
        <p>
          {username} ya tiene cuenta en tu taller{role === 'owner' && ', y es responsable'}.
        </p>
      </DoneNotice>
      <InvitationCard invitation={invitationFor(username, password)} />
      <Button look="second" onClick={goBack}>
        Ver las cuentas
      </Button>
    </>
  )
}

/** Sin conexión no se sabe si se ha creado: se mira en la lista antes de repetirlo. */
const seeAccounts = ({ code }: ApiError) =>
  code === 'no_connection' && (
    <ButtonLink look="second" to={ACCOUNTS_PATH}>
      Ver las cuentas
    </ButtonLink>
  )

function NewAccountForm({ onCreated }: { onCreated: (created: NewAccountResponse) => void }) {
  const [draft, setDraft] = useState(EMPTY)
  const change = (part: Partial<NewAccountRequest>) => setDraft({ ...draft, ...part })
  const create = async () => {
    try {
      onCreated(await accountsApi.create(draft))
    } catch (cause) {
      throw creationError(cause)
    }
  }
  return (
    <>
      <Form fields={['username']} onSubmit={create} errorHelp={seeAccounts}>
        {(isSending) => (
          <>
            <UsernameField label="Usuario" {...bindTo(draft, change)('username')} />
            <ChoiceField
              label="Qué podrá hacer"
              hint="Después no se puede cambiar."
              options={ROLES}
              value={draft.role}
              onChange={(role) => change({ role })}
            />
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Creando…' : 'Crear cuenta'}
            </Button>
          </>
        )}
      </Form>
      <UnsavedChanges hasChanges={() => draft.username !== ''} />
    </>
  )
}
