import { useState, type ReactNode } from 'react'

import { Form } from '../../components/Form'
import { toApiError } from '../../lib/api'
import type { DocumentResponse } from '../../lib/api-types'
import type { Category } from '../../lib/categories'
import { documentsApi } from '../../lib/documents'
import { ChosenFile } from './ChooseFile'
import { DateFields } from './DateFields'
import {
  ensureDatesInOrder,
  ensureSaysWhatFor,
  newDocumentOf,
  type UploadDraft,
} from './document-draft'
import { DocumentFields } from './DocumentFields'
import styles from './documents.module.css'
import { LinkPicker, LinksField, type Picking } from './LinksField'
import { RepeatedDocument } from './RepeatedDocument'
import { SendingStatus } from './SendingStatus'
import { useUpload } from './use-upload'

const FIELDS = [
  'file',
  'title',
  'kind',
  'category_id',
  'is_general',
  'brands',
  'vehicle_ids',
  'model_ids',
  'issued_on',
  'expires_on',
]

interface UploadDetailsProps {
  file: File
  draft: UploadDraft
  categories: readonly Category[]
  /** Por qué no vale otro que se ha querido poner en su lugar. */
  notice: ReactNode
  onChange: (part: Partial<UploadDraft>) => void
  onPick: (file: File) => void
  /** Ya está en el taller, o ya estaba: a su ficha. */
  onDone: (id: string) => void
}

export function UploadDetails(props: UploadDetailsProps) {
  const { file, draft, categories, notice, onChange, onPick, onDone } = props
  const [picking, setPicking] = useState<Picking>(null)
  const { sent, cancel, repeated, submit } = useSubmit(props)
  return (
    <section ref={focusOnMount} tabIndex={-1} aria-label="Datos del documento">
      <Form fields={FIELDS} onSubmit={submit}>
        {(isSending) => (
          <>
            <fieldset disabled={isSending} className={styles.fields}>
              <ChosenFile file={file} onPick={onPick}>
                {notice}
              </ChosenFile>
              <DocumentFields draft={draft} onChange={onChange} categories={categories} />
              <LinksField links={draft} onChange={onChange} onPick={setPicking} />
              <DateFields draft={draft} onChange={onChange} />
            </fieldset>
            <p>Solo lo verá tu taller.</p>
            {repeated ? (
              // Subirlo otra vez daría lo mismo: hasta que se elija otro fichero, no se ofrece.
              <RepeatedDocument {...repeated} links={draft} onDone={onDone} />
            ) : (
              <SendingStatus {...{ sent, file, isSending }} onCancel={cancel} />
            )}
          </>
        )}
      </Form>
      <LinkPicker {...{ picking, onChange }} links={draft} onClose={() => setPicking(null)} />
    </section>
  )
}

/** Al elegir el fichero, el botón que se ha pulsado desaparece: el teclado va a lo nuevo. */
const focusOnMount = (element: HTMLElement | null) => {
  element?.focus({ preventScroll: true })
  if (element) window.scrollTo(0, 0)
}

interface Repeated {
  /** Lo que dice el servidor: si es del taller, si está compartido o si está en la papelera. */
  message: string
  document: DocumentResponse
}

function useSubmit({ file, draft, onDone }: UploadDetailsProps) {
  const { sent, run, cancel } = useUpload()
  const [repeated, setRepeated] = useState<Repeated | null>(null)
  const submit = async () => {
    setRepeated(null)
    // Antes de enviar el fichero: puede tardar, y lo devolvería por lo mismo.
    ensureSaysWhatFor(draft)
    ensureDatesInOrder(draft)
    try {
      const created = await run(newDocumentOf(draft, file))
      if (created) onDone(created.id)
    } catch (cause) {
      const { message, details } = toApiError(cause)
      if (typeof details.existing_id !== 'string') throw cause
      setRepeated({ message, document: await documentsApi.get(details.existing_id) })
    }
  }
  return { sent, cancel, repeated, submit }
}
