import { useCallback, useRef, useState } from 'react'
import { useParams } from 'react-router-dom'

import { Button } from '../../components/Button'
import { TextArea } from '../../components/Field'
import { Form } from '../../components/Form'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import type { DocumentResponse } from '../../lib/api-types'
import { loadCategories, type Category } from '../../lib/categories'
import { documentsApi } from '../../lib/documents'
import { bindTo } from '../../lib/form-values'
import { useGoBack } from '../../lib/navigation'
import { useRole } from '../../lib/session'
import { useLoad } from '../../lib/use-load'
import {
  canCorrect,
  changesOf,
  draftOf,
  ensureDatesInOrder,
  ensureSaysWhatFor,
  hasSameLinks,
  isSameDraft,
  saveVehicles,
  type EditDraft,
  type Links,
} from './document-draft'
import { DateFields } from './DateFields'
import { DocumentFields } from './DocumentFields'
import { LinkPicker, LinksField, type Picking } from './LinksField'
import { loadLinks } from './load-links'

export function EditDocumentPage() {
  const { id = '' } = useParams()
  const role = useRole()
  const { loaded } = useLoad(useCallback((signal: AbortSignal) => loadToEdit(id, signal), [id]))
  const canChange = loaded.status !== 'ready' || canCorrect(loaded.data.document, role)
  return (
    <Page title={canChange ? 'Corregir datos' : 'Elegir mis coches'} parent={`/documentos/${id}`}>
      <Loaded from={loaded}>{(data) => <EditForm {...data} canChange={canChange} />}</Loaded>
    </Page>
  )
}

interface ToEdit {
  document: DocumentResponse
  links: Links
  categories: readonly Category[]
}

async function loadToEdit(id: string, signal: AbortSignal): Promise<ToEdit> {
  const document = await documentsApi.get(id, signal)
  const [links, categories] = await Promise.all([
    loadLinks(document, signal),
    loadCategories(signal),
  ])
  return { document, links, categories }
}

const FIELDS = [
  'title',
  'kind',
  'category_id',
  'description',
  'issued_on',
  'expires_on',
  'is_general',
  'brands',
  'vehicle_ids',
  'model_ids',
]

interface EditFormProps extends ToEdit {
  /** Si no, solo se eligen los coches del taller: lo comparte otro. */
  canChange: boolean
}

function EditForm({ document, links, categories, canChange }: EditFormProps) {
  const [initial] = useState(() => draftOf(document, links))
  const [draft, setDraft] = useState(initial)
  const [picking, setPicking] = useState<Picking>(null)
  const { save, isSaved } = useSave(document.id, initial, draft, canChange)
  const change = (part: Partial<EditDraft>) => setDraft({ ...draft, ...part })
  return (
    <>
      <Form fields={FIELDS} onSubmit={save}>
        {(isSending) => (
          <>
            {canChange && document.is_shared && (
              <p>Lo ven todos los talleres: no pongas matrículas ni datos de nadie.</p>
            )}
            {canChange && <OwnFields {...{ draft, categories }} onChange={change} />}
            <LinksField
              links={draft}
              onChange={change}
              onPick={setPicking}
              onlyVehicles={!canChange}
            />
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Guardando…' : 'Guardar'}
            </Button>
          </>
        )}
      </Form>
      <LinkPicker
        picking={picking}
        links={draft}
        onChange={change}
        onClose={() => setPicking(null)}
      />
      <UnsavedChanges hasChanges={() => !isSaved.current && !isSameDraft(draft, initial)} />
    </>
  )
}

interface OwnFieldsProps {
  draft: EditDraft
  categories: readonly Category[]
  onChange: (part: Partial<EditDraft>) => void
}

function OwnFields({ draft, categories, onChange }: OwnFieldsProps) {
  return (
    <>
      <DocumentFields draft={draft} onChange={onChange} categories={categories} />
      <TextArea
        label="Descripción"
        {...bindTo(draft, onChange)('description')}
        hint="Es opcional."
        maxLength={2000}
      />
      <DateFields draft={draft} onChange={onChange} />
    </>
  )
}

/**
 * Guarda lo que ha cambiado y vuelve a la ficha. Si falla a medias, repetirlo termina lo que falta.
 * Al cambiar para qué coches sirve, no se deja sin nada. En lo que comparte otro taller, lo demás es
 * suyo: quitar los coches propios siempre se puede.
 */
function useSave(id: string, initial: EditDraft, draft: EditDraft, canChange: boolean) {
  const goBack = useGoBack(`/documentos/${id}`)
  const isSaved = useRef(false)
  const save = async () => {
    if (canChange && !hasSameLinks(draft, initial)) ensureSaysWhatFor(draft)
    ensureDatesInOrder(draft)
    const changes = changesOf(initial, draft)
    if (Object.keys(changes).length > 0) await documentsApi.change(id, changes)
    await saveVehicles(id, initial, draft)
    isSaved.current = true
    goBack()
  }
  return { save, isSaved }
}
