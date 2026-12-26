import { useCallback } from 'react'

import { Growing } from '../../components/Growing'
import { Loaded } from '../../components/Loaded'
import { ResetPassword } from '../../components/ResetPassword'
import { Row, Rows } from '../../components/Rows'
import type { Account } from '../../lib/accounts'
import { usePages, type Page } from '../../lib/use-pages'
import { workshopsApi, type Workshop } from '../../lib/workshops'
import styles from './admin.module.css'

const PAGE_SIZE = 50

export function Owners({ workshop: { id, is_active } }: { workshop: Workshop }) {
  const { loaded, setData, more } = usePages(
    useCallback(
      (offset: number, signal?: AbortSignal) =>
        workshopsApi.owners(id, { limit: PAGE_SIZE, offset }, signal),
      [id],
    ),
  )
  return (
    <section className={styles.section}>
      <h2>Responsables</h2>
      <Loaded from={loaded}>
        {(page) => (
          <Growing page={page} more={more}>
            <Rows>
              {page.items.map((owner) => (
                <Row key={owner.id} title={owner.username} note={noteOf(owner)}>
                  {/* Si no van a poder entrar, una invitación no les sirve de nada. */}
                  {is_active && owner.is_active && (
                    <div>
                      <ResetPassword
                        account={owner}
                        onReset={() => setData(withReset(page, owner))}
                      />
                    </div>
                  )}
                </Row>
              ))}
            </Rows>
          </Growing>
        )}
      </Loaded>
    </section>
  )
}

function withReset(page: Page<Account>, reset: Account): Page<Account> {
  const items = page.items.map((one) =>
    one.id === reset.id ? { ...one, must_change_password: true } : one,
  )
  return { ...page, items }
}

function noteOf({ is_active, must_change_password }: Account): string | undefined {
  if (!is_active) return 'Cuenta desactivada'
  return must_change_password ? 'Contraseña temporal sin cambiar' : undefined
}
