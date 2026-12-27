import { Button } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import type { DocumentChangeRequest, DocumentResponse } from '../../lib/api-types'
import { DOCUMENT_KIND_NAMES, documentsApi } from '../../lib/documents'
import { useRole } from '../../lib/session'
import { useSending } from '../../lib/use-sending'
import { modelTitle } from '../../lib/vehicles'
import { canCorrect, NO_LINKS, without, type Links } from './document-draft'
import styles from './documents.module.css'

interface RepeatedDocumentProps {
  message: string
  document: DocumentResponse
  /** Lo que se había elegido para el que se quería subir. */
  links: Links
  onDone: (id: string) => void
}

/** El fichero ya está: se ofrece verlo y lo que se puede hacer con él, sin subirlo otra vez (DOC-R003). */
export function RepeatedDocument({ message, document, links, onDone }: RepeatedDocumentProps) {
  const { isSending, error, send } = useSending()
  const canChange = canCorrect(document, useRole())
  const missing = missingLinks(document, links, canChange)
  const action = actionName(document, missing)
  const use = async () => {
    await addLinks(document, missing)
    onDone(document.id)
  }
  return (
    <div
      ref={focusOnMount}
      role="group"
      aria-label={message}
      tabIndex={-1}
      className={styles.notice}
    >
      <p>{message}:</p>
      <p>
        <strong>{document.title}</strong>
        <br />
        {DOCUMENT_KIND_NAMES[document.kind]}
      </p>
      {error && <ErrorNotice error={error} />}
      {action !== null && (
        <Button disabled={isSending} onClick={() => void send(use)}>
          {action}
        </Button>
      )}
      <Button look="second" onClick={() => onDone(document.id)}>
        Ver el documento
      </Button>
    </div>
  )
}

/** El botón que se ha pulsado desaparece: el teclado viene aquí. */
const focusOnMount = (element: HTMLElement | null) => element?.focus()

/**
 * De los coches y modelos elegidos, los que le faltan. En uno de otro taller, solo se pueden añadir
 * los coches propios. Uno general ya sirve para todos los modelos, y no admite ninguno (DOC-R002).
 */
function missingLinks(document: DocumentResponse, links: Links, canChange: boolean): Links {
  const linked = (ids: readonly string[]) => ids.map((id) => ({ id }))
  const takesModels = canChange && !document.is_general
  return {
    ...NO_LINKS,
    vehicles: without(links.vehicles, linked(document.vehicle_ids)),
    models: takesModels ? without(links.models, linked(document.model_ids)) : [],
  }
}

/** «Recuperarlo y vincularlo a Ibiza rojo», o `null` si no hay nada que hacer. */
function actionName({ is_trashed }: DocumentResponse, { vehicles, models }: Links): string | null {
  const names = [...vehicles.map(({ alias }) => alias), ...models.map(modelTitle)]
  const to = names.length === 1 ? names[0] : `los ${names.length} que has elegido`
  if (names.length === 0) return is_trashed ? 'Recuperarlo' : null
  return is_trashed ? `Recuperarlo y vincularlo a ${to}` : `Vincularlo a ${to}`
}

async function addLinks(document: DocumentResponse, { vehicles, models }: Links): Promise<void> {
  const changes: DocumentChangeRequest = {}
  if (document.is_trashed) changes.is_trashed = false
  if (models.length > 0) changes.model_ids = [...document.model_ids, ...models.map(({ id }) => id)]
  if (Object.keys(changes).length > 0) await documentsApi.change(document.id, changes)
  for (const { id } of vehicles) await documentsApi.link(document.id, id)
}
