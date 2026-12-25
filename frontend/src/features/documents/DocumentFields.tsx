import { SelectField, TextField } from '../../components/Field'
import { categoryNames, type Category } from '../../lib/categories'
import { DOCUMENT_KIND_NAMES } from '../../lib/documents'
import { bindTo } from '../../lib/form-values'
import type { DocumentDraft } from './document-draft'

interface DocumentFieldsProps {
  draft: DocumentDraft
  onChange: (part: Partial<DocumentDraft>) => void
  categories: readonly Category[]
}

/** Lo obligatorio de un documento (DOC-R001). */
export function DocumentFields({ draft, onChange, categories }: DocumentFieldsProps) {
  const bind = bindTo(draft, onChange)
  return (
    <>
      <TextField label="Título" {...bind('title')} maxLength={150} autoComplete="off" required />
      <SelectField
        label="Qué es"
        {...bind('kind')}
        options={DOCUMENT_KIND_NAMES}
        placeholder="Elige el tipo"
      />
      <SelectField
        label="De qué trata"
        {...bind('category_id')}
        options={categoryNames(categories)}
        placeholder="Elige la categoría"
      />
    </>
  )
}
