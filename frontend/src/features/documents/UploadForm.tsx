import { useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { ErrorNotice } from '../../components/ErrorNotice'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import { fieldError, type ApiError } from '../../lib/api'
import type { Category } from '../../lib/categories'
import type { Vehicle } from '../../lib/vehicles'
import { problemOf } from './chosen-file'
import { ChooseFile } from './ChooseFile'
import { emptyUpload, isSameDraft, withFile, type UploadDraft } from './document-draft'
import { UploadDetails } from './UploadDetails'

interface UploadFormProps {
  categories: readonly Category[]
  maxMb: number
  /** Si se viene de su ficha. */
  vehicle: Vehicle | null
  /** Si se viene de explorarla. */
  categoryId?: string
}

/** Primero el fichero, y después sus datos. */
export function UploadForm({ categories, maxMb, vehicle, categoryId }: UploadFormProps) {
  const [initial] = useState(() => {
    const isKnown = categories.some(({ id }) => id === categoryId)
    return emptyUpload(vehicle, isKnown ? categoryId : undefined)
  })
  const [draft, setDraft] = useState(initial)
  const [problem, setProblem] = useState<ApiError | null>(null)
  /** Cada fichero que se elige tiene el suyo: lo que se dijo del anterior ya no cuenta. */
  const [turn, setTurn] = useState(0)
  const { isDone, finish } = useFinish()

  const pick = (file: File) => {
    const text = problemOf(file, maxMb)
    setProblem(text === null ? null : fieldError('file', text))
    if (text !== null) return
    setDraft(withFile(draft, file))
    setTurn(turn + 1)
  }
  const notice = problem && <ErrorNotice error={problem} />
  const { file } = draft
  return (
    <>
      {file === null ? (
        <ChooseFile maxMb={maxMb} onPick={pick}>
          {notice}
        </ChooseFile>
      ) : (
        <UploadDetails
          key={turn}
          {...{ file, draft, categories, notice }}
          onChange={(part: Partial<UploadDraft>) => setDraft({ ...draft, ...part })}
          onPick={pick}
          onDone={finish}
        />
      )}
      <UnsavedChanges hasChanges={() => !isDone.current && !isSameDraft(draft, initial)} />
    </>
  )
}

/** Ya no hay nada que perder: a la ficha del documento. */
function useFinish() {
  const navigate = useNavigate()
  const isDone = useRef(false)
  const finish = (id: string) => {
    isDone.current = true
    // `replace`: al volver desde la ficha no reaparece el formulario, ya vacío.
    navigate(`/documentos/${id}`, { replace: true })
  }
  return { isDone, finish }
}
