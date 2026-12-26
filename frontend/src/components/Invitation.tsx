import { useState } from 'react'

import { addressForOthers, invitationText, type Invitation } from '../lib/invitations'
import { Button } from './Button'
import styles from './Invitation.module.css'

/** Lo que hay que pasarle a quien va a entrar. La web no lo envía: se copia o se comparte (ADM-R002). */
export function InvitationCard({ invitation }: { invitation: Invitation }) {
  const address = addressForOthers(window.location)
  const text = invitationText(invitation, address)
  const [before, after] = text.split(invitation.temporaryPassword)
  return (
    <section className={styles.invitation} aria-label="Invitación">
      <p>
        Pásale esto a {invitation.username}. No se volverá a ver: si se pierde, restablece su
        contraseña y saldrá otra.
      </p>
      {address === null && (
        <p>
          <strong>Falta la dirección.</strong> Estás usando la de este equipo, que a los demás no
          les sirve. Añádela tú.
        </p>
      )}
      <p className={styles.text} data-first tabIndex={-1}>
        {before}
        <span className={styles.password}>{invitation.temporaryPassword}</span>
        {after}
      </p>
      <WaysToSend text={text} />
    </section>
  )
}

type Outcome = 'copied' | 'not_copied' | 'not_sent'

const OUTCOME_TEXTS: Record<Outcome, string> = {
  copied: 'Copiado. Ya puedes pegarlo donde quieras.',
  not_copied: 'No se ha podido copiar. Selecciona el texto y cópialo tú.',
  not_sent: 'No se ha podido enviar. Copia el texto y pásaselo tú.',
}

/** Solo lo que admite el navegador. Los dos exigen una conexión cifrada, o el propio equipo. */
function WaysToSend({ text }: { text: string }) {
  const [outcome, setOutcome] = useState<Outcome | null>(null)
  const copy = () =>
    navigator.clipboard.writeText(text).then(
      () => setOutcome('copied'),
      () => setOutcome('not_copied'),
    )
  const share = () =>
    navigator.share({ text }).then(
      () => setOutcome(null),
      (cause: unknown) => setOutcome(isCancelled(cause) ? null : 'not_sent'),
    )
  return (
    <>
      {'clipboard' in navigator && <Button onClick={() => void copy()}>Copiar</Button>}
      {'share' in navigator && (
        <Button look="second" onClick={() => void share()}>
          Enviar
        </Button>
      )}
      {outcome !== null && (
        <p
          role={outcome === 'copied' ? 'status' : 'alert'}
          className={outcome === 'copied' ? undefined : styles.failed}
        >
          {OUTCOME_TEXTS[outcome]}
        </p>
      )}
    </>
  )
}

/** Cerrar el menú de compartir sin elegir nada no es un fallo. */
function isCancelled(cause: unknown): boolean {
  return cause instanceof DOMException && cause.name === 'AbortError'
}
