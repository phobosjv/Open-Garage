import { useEffect, useRef, useState, type ReactNode } from 'react'

import { canDelete, type Annotation } from '../lib/annotations'
import type { DocumentResponse } from '../lib/api-types'
import { dayOf } from '../lib/dates'
import { hasPages } from '../lib/documents'
import { useRole } from '../lib/session'
import {
  correctionOf,
  newWriting,
  type AnnotationsState,
  type Writing,
} from '../lib/use-annotations'
import type { Page } from '../lib/use-pages'
import { AnnotationForm } from './AnnotationForm'
import styles from './Annotations.module.css'
import { Button } from './Button'
import { ConfirmDialog } from './ConfirmDialog'
import { Growing } from './Growing'
import { Icon } from './Icon'
import { Loaded } from './Loaded'

interface AnnotationsProps {
  document: DocumentResponse
  /** Lo que da `useAnnotations`. Lo guarda quien las enseña: lo escrito sigue ahí si se cierran. */
  state: AnnotationsState
  /** La página que se está viendo: una nueva ya la trae. */
  page?: number
  /** Lo que lleva a esa página. Sin ello, solo se dice cuál es. */
  linkTo?: (page: number) => ReactNode
}

/** Las del taller en un documento, en la ficha y en el visor (AC-023). */
export function Annotations({ document, state, page, linkTo }: AnnotationsProps) {
  const { loaded, more, writing, setWriting, save } = state
  const withPage = hasPages(document)
  const { box, moveTo } = useKeyboardAfter()
  const stop = () => {
    setWriting(null)
    moveTo(writing?.id ?? null)
  }
  return (
    <Loaded from={loaded}>
      {(notes) => (
        <div ref={box} className={styles.annotations}>
          {document.is_shared && <p>Solo las ve tu taller, aunque el documento sea compartido.</p>}
          {writing ? (
            <AnnotationForm
              writing={writing}
              withPage={withPage}
              onChange={setWriting}
              onSave={async () => moveTo(await save(writing))}
              onCancel={stop}
            />
          ) : (
            <Button look="second" onClick={() => setWriting(newWriting(page ?? null))}>
              Añadir anotación
            </Button>
          )}
          {notes.total === 0 && !writing && <p>Aún no hay ninguna.</p>}
          <Growing page={notes} more={more}>
            <List notes={notes} state={state} linkTo={linkTo} onDeleted={() => moveTo(null)} />
          </Growing>
        </div>
      )}
    </Loaded>
  )
}

/** Un formulario que se cierra o una anotación que se borra se llevan el teclado con ellos. */
function useKeyboardAfter() {
  const box = useRef<HTMLDivElement>(null)
  const [last, setLast] = useState<{ id: string | null } | null>(null)
  useEffect(() => {
    if (last === null) return
    const items = [...(box.current?.querySelectorAll<HTMLElement>('li') ?? [])]
    const item = items.find(({ dataset }) => dataset.id === last.id)
    const target = item ?? box.current?.querySelector('button')
    target?.focus()
  }, [last])
  return { box, moveTo: (id: string | null) => setLast({ id }) }
}

interface ListProps extends Pick<AnnotationsProps, 'state' | 'linkTo'> {
  notes: Page<Annotation>
  onDeleted: () => void
}

function List({ notes: { items }, state, linkTo, onDeleted }: ListProps) {
  const { writing, setWriting, remove } = state
  const [doomed, setDoomed] = useState<Annotation | null>(null)
  const shown = items.filter(({ id }) => id !== writing?.id)
  return (
    <>
      {shown.length > 0 && (
        <ul role="list" className={styles.list}>
          {shown.map((one) => (
            <li key={one.id} data-id={one.id} tabIndex={-1}>
              {one.page !== null && <PageOf page={one.page} linkTo={linkTo} />}
              <Note annotation={one}>
                {!writing && <Actions {...{ one, setWriting, setDoomed }} />}
              </Note>
            </li>
          ))}
        </ul>
      )}
      {doomed && (
        <Delete
          onClose={() => setDoomed(null)}
          onDelete={async () => {
            await remove(doomed.id)
            setDoomed(null)
            onDeleted()
          }}
        />
      )}
    </>
  )
}

function PageOf({ page, linkTo }: { page: number } & Pick<AnnotationsProps, 'linkTo'>) {
  return <div className={styles.page}>{linkTo ? linkTo(page) : <PageNumber page={page} />}</div>
}

/** «pág. 42», como en lo que se encuentra al buscar. */
export function PageNumber({ page }: { page: number }) {
  return (
    <span className={styles.number}>
      pág. <b>{page}</b>
    </span>
  )
}

/** Lo que alguien ha escrito es texto, nunca código (WEB-R004). */
function Note({ annotation, children }: { annotation: Annotation; children: ReactNode }) {
  const { text, author, created_at, updated_at } = annotation
  return (
    <div className={styles.note}>
      <p className={styles.text}>{text}</p>
      <p className={styles.signature}>
        {author}, {dayOf(created_at)}
        {updated_at !== null && `. Corregida el ${dayOf(updated_at)}`}
      </p>
      {children}
    </div>
  )
}

interface ActionsProps {
  one: Annotation
  setWriting: (writing: Writing) => void
  setDoomed: (annotation: Annotation) => void
}

/** Solo lo que esta cuenta puede hacer con ella (DOC-R015). */
function Actions({ one, setWriting, setDoomed }: ActionsProps) {
  const role = useRole()
  if (role === null || !canDelete(one, role)) return null
  return (
    <div className={styles.actions}>
      {one.is_own && (
        <Button look="action" onClick={() => setWriting(correctionOf(one))}>
          <Icon name="edit" />
          Corregir
        </Button>
      )}
      <Button look="danger" onClick={() => setDoomed(one)}>
        Borrar
      </Button>
    </div>
  )
}

function Delete({ onClose, onDelete }: { onClose: () => void; onDelete: () => Promise<void> }) {
  return (
    <ConfirmDialog
      title="¿Borrar la anotación?"
      keep="Dejarla"
      action="Borrar anotación"
      onConfirm={onDelete}
      onClose={onClose}
    >
      <p>Se borra para siempre: las anotaciones no pasan por la papelera.</p>
    </ConfirmDialog>
  )
}
