import { ButtonLink } from '../../components/Button'
import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { Row, Rows } from '../../components/Rows'
import { accountsApi, type Account } from '../../lib/accounts'
import type { Role } from '../../lib/api-types'
import { useOwnAccount } from '../../lib/session'
import { usePages } from '../../lib/use-pages'
import { AccountActions } from './AccountActions'

const PAGE_SIZE = 50

const loadAccounts = (offset: number, signal?: AbortSignal) =>
  accountsApi.list({ limit: PAGE_SIZE, offset }, signal)

export function AccountsPage() {
  const { loaded, update, more } = usePages(loadAccounts)
  const own = useOwnAccount()
  return (
    <Page
      title="Cuentas de tu taller"
      parent="/"
      footer={
        <ButtonLink look="main" to="/cuentas/nueva">
          Añadir cuenta
        </ButtonLink>
      }
    >
      <Loaded from={loaded}>
        {(page) => (
          <Growing page={page} more={more}>
            <Rows>
              {page.items.map((account) => (
                <AccountRow
                  key={account.id}
                  account={account}
                  isOwn={account.id === own?.id}
                  onChange={(changes) => update(account.id, changes)}
                />
              ))}
            </Rows>
          </Growing>
        )}
      </Loaded>
    </Page>
  )
}

interface AccountRowProps {
  account: Account
  isOwn: boolean
  onChange: (changes: Partial<Account>) => void
}

/** La propia se cambia en el menú, y una `admin`, solo en el servidor (IDN-R004). */
function AccountRow({ account, isOwn, onChange }: AccountRowProps) {
  const canManage = !isOwn && account.role !== 'admin'
  return (
    <Row title={account.username} note={noteOf(account, isOwn)}>
      {canManage && <AccountActions account={account} onChange={onChange} />}
    </Row>
  )
}

const ROLE_NOTES: Record<Role, string> = {
  user: '',
  owner: 'responsable',
  admin: 'cuenta de administración',
}

function noteOf({ role, is_active, must_change_password }: Account, isOwn: boolean): string {
  const facts = [isOwn ? 'tú' : '', ROLE_NOTES[role]]
  if (!is_active) facts.push('desactivada')
  else if (must_change_password) facts.push('contraseña temporal sin cambiar')
  const text = facts.filter((fact) => fact !== '').join(', ')
  return text.charAt(0).toUpperCase() + text.slice(1)
}
