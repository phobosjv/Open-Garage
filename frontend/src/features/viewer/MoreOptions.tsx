import { useState } from 'react'

import { Button, FileLink, IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import type { DocumentResponse } from '../../lib/api-types'
import { downloadUrl, openUrl } from '../../lib/documents'
import type { Chapter } from './pdf'
import styles from './viewer.module.css'

export interface MoreOptionsProps {
  document: DocumentResponse
  /** Por la que se está, para abrirlo por ella en otra pestaña. Una foto no tiene. */
  page?: number
  /** El índice, si el PDF lo lleva. */
  chapters?: readonly Chapter[]
  onChapter?: (chapter: Chapter) => void
}

export function MoreOptions({ document, page, chapters = [], onChapter }: MoreOptionsProps) {
  const [open, setOpen] = useState<'menu' | 'chapters' | null>(null)
  const close = () => setOpen(null)
  return (
    <>
      <IconButton icon="more" label="Más opciones" onClick={() => setOpen('menu')} />
      {open === 'menu' && (
        <Dialog title="Más opciones" onClose={close}>
          {chapters.length > 0 && (
            <Button look="link" onClick={() => setOpen('chapters')}>
              Índice
            </Button>
          )}
          <DocumentLinks document={document} page={page} />
        </Dialog>
      )}
      {open === 'chapters' && (
        <Dialog title="Índice" onClose={close}>
          <Chapters
            chapters={chapters}
            onChoose={(chapter) => {
              close()
              onChapter?.(chapter)
            }}
          />
        </Dialog>
      )}
    </>
  )
}

/** Lo que siempre se puede hacer con él, aunque aquí no se vea. */
export function DocumentLinks({ document, page }: Pick<MoreOptionsProps, 'document' | 'page'>) {
  const url = openUrl(document, page)
  return (
    <>
      {url !== null && (
        <FileLink look="link" href={url}>
          Abrir en otra pestaña
        </FileLink>
      )}
      <FileLink look="link" href={downloadUrl(document.id)} isDownload>
        Descargar
      </FileLink>
    </>
  )
}

interface ChaptersProps {
  chapters: readonly Chapter[]
  onChoose: (chapter: Chapter) => void
}

function Chapters({ chapters, onChoose }: ChaptersProps) {
  return (
    <ul role="list" className={styles.chapters}>
      {chapters.map((chapter, index) => (
        // Los que cuelgan de otro, más adentro. A partir de ahí ya no cabría el título.
        <li key={index} style={{ paddingLeft: `${Math.min(chapter.level, 4)}rem` }}>
          {chapter.target === null ? (
            <span>{chapter.title}</span>
          ) : (
            <Button look="link" onClick={() => onChoose(chapter)}>
              {chapter.title}
            </Button>
          )}
        </li>
      ))}
    </ul>
  )
}
