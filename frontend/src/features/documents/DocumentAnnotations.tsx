import { Annotations, PageNumber } from '../../components/Annotations'
import { ButtonLink } from '../../components/Button'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import type { DocumentResponse } from '../../lib/api-types'
import { viewerPath, type ViewerLocationState } from '../../lib/documents'
import { hasChanges, useAnnotations } from '../../lib/use-annotations'
import styles from './documents.module.css'

/** Las anotaciones, en la ficha. Su página lleva al visor, abierto por ella. */
export function DocumentAnnotations({ document }: { document: DocumentResponse }) {
  const state = useAnnotations(document.id)
  const viewer = viewerPath(document)
  const linkTo = (path: string, page: number) => {
    const state: ViewerLocationState = { page }
    return (
      <ButtonLink look="action" to={path} state={state}>
        <PageNumber page={page} />
      </ButtonLink>
    )
  }
  return (
    <section className={styles.annotations}>
      <h2>Anotaciones</h2>
      <Annotations
        document={document}
        state={state}
        linkTo={viewer === null ? undefined : (page) => linkTo(viewer, page)}
      />
      <UnsavedChanges hasChanges={() => hasChanges(state.writing)} />
    </section>
  )
}
