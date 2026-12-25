import { useEffect, useRef, useState } from 'react'

import { bindTo } from '../lib/form-values'
import { hasChanges, type Writing } from '../lib/use-annotations'
import styles from './Annotations.module.css'
import { Button } from './Button'
import { Dialog } from './Dialog'
import { TextArea, TextField } from './Field'
import { Form } from './Form'

interface AnnotationFormProps {
  writing: Writing
  /** Si el documento tiene páginas, se puede decir en cuál. */
  withPage: boolean
  onChange: (writing: Writing) => void
  onSave: () => Promise<void>
  onCancel: () => void
}

export function AnnotationForm(props: AnnotationFormProps) {
  const { writing, withPage, onChange, onSave, onCancel } = props
  const { id, draft, isLost } = writing
  const [isAsking, setAsking] = useState(false)
  const bind = bindTo(draft, (part) => onChange({ ...writing, draft: { ...draft, ...part } }))
  return (
    <div ref={useStartWriting()} className={styles.form}>
      <h3>{id === null ? 'Nueva anotación' : 'Corregir anotación'}</h3>
      {isLost && <p>Lo que has escrito sigue aquí. Si lo guardas, será una anotación nueva.</p>}
      <Form fields={withPage ? ['text', 'page'] : ['text']} onSubmit={onSave}>
        {(isSending) => (
          <>
            <TextArea label="Texto" {...bind('text')} maxLength={4000} required />
            {withPage && (
              <TextField
                label="Página"
                {...bind('page')}
                hint="Es opcional."
                inputMode="numeric"
                autoComplete="off"
              />
            )}
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Guardando…' : 'Guardar'}
            </Button>
          </>
        )}
      </Form>
      <Button look="second" onClick={() => (hasChanges(writing) ? setAsking(true) : onCancel())}>
        Cancelar
      </Button>
      {isAsking && <Discard onStay={() => setAsking(false)} onDiscard={onCancel} />}
    </div>
  )
}

/** Se empieza escribiendo, detrás de lo que ya hubiera. */
function useStartWriting() {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const text = box.current?.querySelector('textarea')
    text?.focus()
    text?.setSelectionRange(text.value.length, text.value.length)
  }, [])
  return box
}

function Discard({ onStay, onDiscard }: { onStay: () => void; onDiscard: () => void }) {
  return (
    <Dialog title="¿Descartar lo escrito?" onClose={onStay}>
      <p>Se perderá lo que no has guardado.</p>
      <Button onClick={onStay}>Seguir escribiendo</Button>
      <Button look="second" onClick={onDiscard}>
        Descartar
      </Button>
    </Dialog>
  )
}
