import { useState } from 'react'

import { Button } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { ModelSearch } from '../../components/ModelSearch'
import type { VehicleModel } from '../../lib/vehicles'
import { EMPTY_MODEL } from './model-draft'
import { ModelForm } from './ModelForm'

interface ModelPickerProps {
  onPick: (model: VehicleModel) => void
  onClose: () => void
}

/** Elegir un modelo, o crearlo si no está, sin salir de lo que se estaba haciendo. */
export function ModelPicker({ onPick, onClose }: ModelPickerProps) {
  const [isCreating, setCreating] = useState(false)
  const [text, setText] = useState('')
  // Aquí, y no en el formulario: volver a buscar no borra lo escrito.
  const [draft, setDraft] = useState(EMPTY_MODEL)

  if (isCreating) {
    return (
      <Dialog key="create" title="Modelo nuevo" onClose={onClose} isSticky>
        <Button look="action" onClick={() => setCreating(false)}>
          Volver a buscar
        </Button>
        <ModelForm draft={draft} onChange={setDraft} onPick={onPick} />
      </Dialog>
    )
  }
  return (
    <Dialog key="search" title="Elige el modelo" onClose={onClose}>
      <ModelSearch text={text} onChange={setText} onPick={onPick} />
      <Button look="second" onClick={() => setCreating(true)}>
        No está: crear modelo
      </Button>
    </Dialog>
  )
}
