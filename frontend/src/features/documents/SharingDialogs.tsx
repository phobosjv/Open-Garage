import { useCallback, useState } from 'react'

import { Button, ButtonLink } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { Dialog } from '../../components/Dialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import { Loaded } from '../../components/Loaded'
import type { DocumentResponse } from '../../lib/api-types'
import { loadCategories } from '../../lib/categories'
import { plainDayOf } from '../../lib/dates'
import { DOCUMENT_KIND_NAMES, isPhoto } from '../../lib/documents'
import { useLoad } from '../../lib/use-load'
import { useSending } from '../../lib/use-sending'
import { modelTitle, type VehicleModel } from '../../lib/vehicles'
import { Datum } from './Datum'
import styles from './documents.module.css'
import { loadLinks } from './load-links'

interface ShareDialogProps {
  document: DocumentResponse
  onConfirm: () => Promise<void>
  onClose: () => void
}

/** Antes de compartirlo, qué verán los demás talleres (AC-024). */
export function ShareDialog({ document, onConfirm, onClose }: ShareDialogProps) {
  // Mientras se prepara, el documento llega cada poco: aquí cuenta como estaba al preguntar.
  const [asked] = useState(document)
  const { loaded } = useLoad(
    useCallback((signal: AbortSignal) => loadWhatIsSeen(asked, signal), [asked]),
  )
  return (
    <Dialog title="¿Compartirlo con todos los talleres?" onClose={onClose}>
      <Loaded from={loaded}>
        {(seen) => (
          <>
            <WhatIsSeen document={asked} {...seen} />
            <ShareButtons onConfirm={onConfirm} onClose={onClose} />
          </>
        )}
      </Loaded>
    </Dialog>
  )
}

interface Seen {
  category: string | undefined
  models: readonly VehicleModel[]
}

async function loadWhatIsSeen(document: DocumentResponse, signal: AbortSignal): Promise<Seen> {
  const { category_id, model_ids } = document
  const [categories, { models }] = await Promise.all([
    loadCategories(signal),
    loadLinks({ is_general: false, brands: [], vehicle_ids: [], model_ids }, signal),
  ])
  return { category: categories.find(({ id }) => id === category_id)?.name, models }
}

function WhatIsSeen({ document, category, models }: Seen & { document: DocumentResponse }) {
  const { title, description, kind, is_general: isGeneral, brands } = document
  const { issued_on, expires_on } = document
  return (
    <>
      <p>Podrán abrirlo y descargarlo, y verán estos datos:</p>
      <dl className={styles.data}>
        <Datum name="Título">{title}</Datum>
        <Datum name="Tipo">{DOCUMENT_KIND_NAMES[kind]}</Datum>
        {category !== undefined && <Datum name="Categoría">{category}</Datum>}
        {issued_on !== null && <Datum name="Fecha">{plainDayOf(issued_on)}</Datum>}
        {expires_on !== null && <Datum name="Caduca">{plainDayOf(expires_on)}</Datum>}
        {isGeneral && <Datum name="Para qué coches">Todos</Datum>}
        {brands.length > 0 && <Datum name="Marcas">{brands.join(', ')}</Datum>}
        {models.length > 0 && <Datum name="Modelos">{models.map(modelTitle).join(', ')}</Datum>}
        {description !== null && (
          <Datum name="Descripción">
            <span className={styles.text}>{description}</span>
          </Datum>
        )}
      </dl>
      <p>Tus coches y tus anotaciones no se comparten.</p>
      <p>
        <strong>Comprueba que no lleva matrículas ni datos de clientes.</strong>
      </p>
      <p>
        {isPhoto(document)
          ? 'La foto se comparte sin el lugar donde se hizo ni los demás datos que añade el móvil.'
          : 'Si el fichero lleva datos internos, como el nombre de su autor, también los verán.'}
      </p>
    </>
  )
}

function ShareButtons({ onConfirm, onClose }: Omit<ShareDialogProps, 'document'>) {
  const { isSending, error, send } = useSending()
  const other = error?.details.existing_id
  return (
    <>
      {error && (
        <ErrorNotice error={error}>
          {typeof other === 'string' && (
            <ButtonLink look="second" to={`/documentos/${other}`}>
              Ver el que ya está
            </ButtonLink>
          )}
        </ErrorNotice>
      )}
      <Button disabled={isSending} onClick={() => void send(onConfirm)}>
        Compartir
      </Button>
      <Button look="second" onClick={onClose}>
        Cancelar
      </Button>
    </>
  )
}

interface StopSharingDialogProps {
  /** Si es lo que falta para enviarlo a la papelera (AC-124). */
  toTrash?: boolean
  onConfirm: () => Promise<void>
  onClose: () => void
}

export function StopSharingDialog(props: StopSharingDialogProps) {
  const { toTrash = false, onConfirm, onClose } = props
  return (
    <ConfirmDialog
      title={toTrash ? 'Antes hay que dejar de compartirlo' : '¿Dejar de compartirlo?'}
      keep={toTrash ? 'Dejarlo como está' : 'Seguir compartiéndolo'}
      action={toTrash ? 'Dejar de compartir y enviar a la papelera' : 'Dejar de compartir'}
      onConfirm={onConfirm}
      onClose={onClose}
    >
      <p>Los demás talleres dejarán de verlo. Lo que ya hayan descargado no se puede retirar.</p>
    </ConfirmDialog>
  )
}

/** A quien no puede dejar de compartirlo se le dice a quién pedirlo (AC-124). */
export function AskToStopSharing({ onClose }: { onClose: () => void }) {
  return (
    <Dialog title="Antes hay que dejar de compartirlo" onClose={onClose}>
      <p>
        Lo ven todos los talleres, y así no se puede enviar a la papelera. Pide a quien es
        responsable de tu taller que deje de compartirlo.
      </p>
      <Button onClick={onClose}>Entendido</Button>
    </Dialog>
  )
}
