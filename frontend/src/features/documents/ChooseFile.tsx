import { useId, type ReactNode } from 'react'

import { FileButton } from '../../components/FileButton'
import { useFieldError } from '../../components/Form'
import { sizeText } from '../../lib/documents'
import { ADMITTED } from './chosen-file'
import styles from './documents.module.css'

interface ChooseFileProps {
  maxMb: number
  onPick: (file: File) => void
  /** Por qué no vale el último que se ha elegido, si es así. */
  children: ReactNode
}

export function ChooseFile({ maxMb, onPick, children }: ChooseFileProps) {
  return (
    <>
      <p>Un PDF, una foto, un texto, un Word o un Excel. Hasta {maxMb} MB.</p>
      {children}
      <FileButton accept={ADMITTED} onPick={onPick}>
        Elegir un fichero
      </FileButton>
      <div className={styles.camera}>
        <FileButton look="second" accept="image/*" camera onPick={onPick}>
          Hacer una foto
        </FileButton>
      </div>
    </>
  )
}

interface ChosenFileProps extends Pick<ChooseFileProps, 'onPick' | 'children'> {
  file: File
}

/** El que se va a subir. Lo que falle por él se dice aquí, y el teclado viene. */
export function ChosenFile({ file, onPick, children }: ChosenFileProps) {
  const id = useId()
  const error = useFieldError('file')
  return (
    <div
      role="group"
      aria-label={file.name}
      aria-describedby={id}
      data-invalid={error !== null}
      tabIndex={-1}
      className={styles.file}
    >
      <div className={styles.name}>
        <strong>{file.name}</strong>
        <span>{sizeText(file.size)}</span>
      </div>
      <p id={id} className={styles.problem}>
        {error}
      </p>
      {children}
      <FileButton look="second" accept={ADMITTED} onPick={onPick}>
        Elegir otro
      </FileButton>
    </div>
  )
}
