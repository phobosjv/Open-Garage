import { useState } from 'react'

import { FileLink, IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { OptionButton, OptionFile, Options, OptionText } from '../../components/Options'
import type { DocumentResponse } from '../../lib/api-types'
import { downloadUrl, openUrl } from '../../lib/documents'
import type { Chapter } from './pdf'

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
          <Options>
            {chapters.length > 0 && (
              <OptionButton onClick={() => setOpen('chapters')}>Índice</OptionButton>
            )}
            <FileOptions document={document} page={page} />
          </Options>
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

type FileProps = Pick<MoreOptionsProps, 'document' | 'page'>

function FileOptions({ document, page }: FileProps) {
  const url = openUrl(document, page)
  return (
    <>
      {url !== null && <OptionFile href={url}>Abrir en otra pestaña</OptionFile>}
      <OptionFile href={downloadUrl(document.id)} isDownload>
        Descargar
      </OptionFile>
    </>
  )
}

/** Lo que siempre se puede hacer con él, aunque aquí no se vea. */
export function DocumentLinks({ document, page }: Pick<MoreOptionsProps, 'document' | 'page'>) {
  const url = openUrl(document, page)
  return (
    <>
      {url !== null && (
        <FileLink look="second" href={url}>
          Abrir en otra pestaña
        </FileLink>
      )}
      <FileLink look="second" href={downloadUrl(document.id)} isDownload>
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
    <Options>
      {chapters.map((chapter, index) => {
        // Los que cuelgan de otro, más adentro. A partir de ahí ya no cabría el título.
        const depth = Math.min(chapter.level, 4)
        return chapter.target === null ? (
          <OptionText key={index} depth={depth}>
            {chapter.title}
          </OptionText>
        ) : (
          <OptionButton key={index} depth={depth} onClick={() => onChoose(chapter)}>
            {chapter.title}
          </OptionButton>
        )
      })}
    </Options>
  )
}
