import { EMPTY_CUSTOMER, type CustomerDraft } from '../lib/customers'
import { bindTo } from '../lib/form-values'
import { Button } from './Button'
import { TextArea, TextField } from './Field'
import { Form } from './Form'

const FIELDS = Object.keys(EMPTY_CUSTOMER)

/** Son datos de otra persona: el navegador no los recuerda ni los manda a un corrector (DATA-R002). */
const PRIVATE = { autoComplete: 'off', autoCorrect: 'off', spellCheck: false } as const

interface CustomerFormProps {
  draft: CustomerDraft
  onChange: (draft: CustomerDraft) => void
  /** Lo que dice el botón. */
  action: string
  onSubmit: () => Promise<void>
}

/** Los tres datos de un cliente, y ninguno más (CUS-R001). */
export function CustomerForm({ draft, onChange, action, onSubmit }: CustomerFormProps) {
  const bind = bindTo(draft, (part) => onChange({ ...draft, ...part }))
  return (
    <Form fields={FIELDS} onSubmit={onSubmit}>
      {(isSending) => (
        <>
          <TextField
            label="Nombre o alias"
            {...bind('name')}
            {...PRIVATE}
            hint="Como lo conocéis en el taller. Por ejemplo, «Paco, el del bar»."
            required
          />
          <TextField
            label="Teléfono"
            {...bind('phone')}
            {...PRIVATE}
            type="tel"
            hint="Es opcional."
          />
          <TextArea label="Notas" {...bind('notes')} {...PRIVATE} hint="Son opcionales." />
          <Button type="submit" disabled={isSending}>
            {isSending ? 'Guardando…' : action}
          </Button>
        </>
      )}
    </Form>
  )
}
