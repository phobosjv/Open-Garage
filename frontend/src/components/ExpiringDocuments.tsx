import { useCallback } from 'react'

import { documentsApi, expiryText, type ExpiringDocument } from '../lib/documents'
import { usePages } from '../lib/use-pages'
import styles from './ExpiringDocuments.module.css'
import { Growing } from './Growing'
import { Loaded } from './Loaded'
import { Row, Rows } from './Rows'

const SHOWN = 5

interface ExpiringDocumentsProps {
  /** Solo los de ese coche. Sin él, los de todo el taller. */
  vehicleId?: string
}

/**
 * «Caduca pronto»: lo que ha caducado y lo que caduca en los próximos 30 días (DOC-R018). Si no hay
 * nada, no sale. Si falla, lo dice: callarse haría creer que no caduca nada.
 */
export function ExpiringDocuments({ vehicleId }: ExpiringDocumentsProps) {
  const { loaded, more } = usePages(
    useCallback(
      (offset: number, signal?: AbortSignal) =>
        documentsApi.expiring({ vehicle_id: vehicleId, limit: SHOWN, offset }, signal),
      [vehicleId],
    ),
  )
  if (loaded.status === 'loading') return null
  if (loaded.status === 'ready' && loaded.data.total === 0) return null
  return (
    <section className={styles.expiring}>
      <h2>Caduca pronto</h2>
      <Loaded from={loaded}>
        {(page) => (
          <Growing page={page} more={more}>
            <Rows>
              {page.items.map((one) => (
                <ExpiringItem key={one.id} {...one} />
              ))}
            </Rows>
          </Growing>
        )}
      </Loaded>
    </section>
  )
}

/** Su título, sus coches y cuándo caduca. Un documento puede ser de varios. */
function ExpiringItem({ document, notice, vehicles }: ExpiringDocument) {
  const { id, title, expires_on } = document
  const cars = vehicles.map(({ alias }) => alias).join(', ')
  return (
    <Row to={`/documentos/${id}`} title={title} note={cars}>
      {expires_on !== null && (
        <p className={notice === 'expired' ? styles.expired : styles.soon}>
          {expiryText(notice, expires_on)}
        </p>
      )}
    </Row>
  )
}
