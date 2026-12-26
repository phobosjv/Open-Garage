import { useState } from 'react'

import { Annotations, PageNumber } from '../../components/Annotations'
import { Button, IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import type { DocumentResponse } from '../../lib/api-types'
import { hasChanges, useAnnotations } from '../../lib/use-annotations'

export interface AnnotationsButtonProps {
  document: DocumentResponse
  /** La que se está viendo. Una foto no tiene. */
  page?: number
  /** Para ir a la de una anotación. Mientras no se pueda, solo se dice cuál es. */
  onPage?: (page: number) => void
}

/** Las anotaciones, sin salir del visor. Lo escrito a medias sigue ahí al cerrarlas (AC-127). */
export function AnnotationsButton({ document, page, onPage }: AnnotationsButtonProps) {
  const [isOpen, setOpen] = useState(false)
  const state = useAnnotations(document.id)
  const { loaded, writing, setWriting } = state
  const isUnsaved = hasChanges(writing)
  const close = () => {
    setOpen(false)
    if (!isUnsaved) setWriting(null)
  }
  const linkTo = (target: number) => (
    <Button look="action" onClick={() => goTo(target)}>
      <PageNumber page={target} />
    </Button>
  )
  const goTo = (target: number) => {
    close()
    onPage?.(target)
  }
  return (
    <>
      <IconButton
        icon="note"
        label="Anotaciones"
        count={loaded.status === 'ready' ? loaded.data.total : 0}
        onClick={() => setOpen(true)}
      />
      {isOpen && (
        <Dialog title="Anotaciones" onClose={close}>
          <Annotations document={document} state={state} page={page} linkTo={onPage && linkTo} />
        </Dialog>
      )}
      <UnsavedChanges hasChanges={() => isUnsaved} />
    </>
  )
}
