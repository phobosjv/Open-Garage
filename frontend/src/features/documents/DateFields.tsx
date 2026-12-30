import { TextField } from '../../components/Field'
import { bindTo } from '../../lib/form-values'
import type { DocumentDraft } from './document-draft'

interface DateFieldsProps {
  draft: DocumentDraft
  onChange: (part: Partial<DocumentDraft>) => void
}

/** Las dos fechas de un documento, las dos opcionales, con el calendario del dispositivo (DOC-R017). */
export function DateFields({ draft, onChange }: DateFieldsProps) {
  const bind = bindTo(draft, onChange)
  return (
    <>
      <TextField label="Fecha del documento" {...bind('issued_on')} type="date" />
      <TextField
        label="Caduca el"
        {...bind('expires_on')}
        type="date"
        hint="Cuándo vence, o cuándo toca la siguiente: la próxima ITV, la próxima revisión."
      />
    </>
  )
}
