import { useRef, useState } from 'react'

import { Button } from '../../components/Button'
import { PickField, TextArea, TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import { bindTo } from '../../lib/form-values'
import { engineText, modelTitle, type Vehicle, type VehicleModel } from '../../lib/vehicles'
import { ModelPicker } from './ModelPicker'
import { EMPTY_VEHICLE, isSameDraft, type VehicleDraft } from './vehicle-draft'

const FIELDS = [...Object.keys(EMPTY_VEHICLE), 'model_id']

interface VehicleFormProps {
  initial: VehicleDraft
  onSave: (draft: VehicleDraft) => Promise<Vehicle>
  /** Ya guardado: a dónde ir. */
  onSaved: (vehicle: Vehicle) => void
}

export function VehicleForm({ initial, onSave, onSaved }: VehicleFormProps) {
  const [draft, setDraft] = useState(initial)
  const [isPicking, setPicking] = useState(false)
  const isSaved = useRef(false)
  const change = (part: Partial<VehicleDraft>) => setDraft({ ...draft, ...part })
  const save = async () => {
    const vehicle = await onSave(draft)
    isSaved.current = true
    onSaved(vehicle)
  }
  const pick = (model: VehicleModel) => {
    change({ model })
    setPicking(false)
  }

  // La ventana va fuera: lleva su propio formulario, y uno dentro de otro no funciona.
  return (
    <>
      <Form fields={FIELDS} onSubmit={save}>
        {(isSending) => (
          <>
            <MainFields draft={draft} onChange={change} onPick={() => setPicking(true)} />
            <OtherFields draft={draft} onChange={change} />
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Guardando…' : 'Guardar'}
            </Button>
          </>
        )}
      </Form>
      {isPicking && <ModelPicker onPick={pick} onClose={() => setPicking(false)} />}
      <UnsavedChanges hasChanges={() => !isSaved.current && !isSameDraft(draft, initial)} />
    </>
  )
}

interface PartProps {
  draft: VehicleDraft
  onChange: (part: Partial<VehicleDraft>) => void
}

function MainFields({ draft, onChange, onPick }: PartProps & { onPick: () => void }) {
  const { model } = draft
  return (
    <>
      <TextField
        label="Alias"
        {...bindTo(draft, onChange)('alias')}
        hint="Como lo llamáis en el taller. Por ejemplo, «Ibiza rojo»."
        autoComplete="off"
        required
      />
      <PickField
        label="Modelo"
        name="model_id"
        value={model && `${modelTitle(model)}, ${engineText(model)}`}
        placeholder="Elige el modelo"
        onPick={onPick}
      />
    </>
  )
}

/** Un dato que se copia tal cual: el móvil no lo corrige, y el navegador no lo recuerda. */
const AS_IS = {
  autoCapitalize: 'characters',
  autoComplete: 'off',
  autoCorrect: 'off',
  spellCheck: false,
} as const

function OtherFields({ draft, onChange }: PartProps) {
  const bind = bindTo(draft, onChange)
  return (
    <>
      <h2>Lo demás es opcional</h2>
      <TextField label="Matrícula" {...bind('plate')} {...AS_IS} />
      <TextField
        label="VIN"
        {...bind('vin')}
        {...AS_IS}
        hint="El número de bastidor, de 17 letras y números."
      />
      <TextField label="Año" {...bind('year')} inputMode="numeric" autoComplete="off" />
      <TextField
        label="Kilómetros"
        {...bind('mileage_km')}
        inputMode="numeric"
        autoComplete="off"
      />
      <TextField label="Color" {...bind('color')} autoComplete="off" />
      <TextArea label="Notas" {...bind('notes')} />
    </>
  )
}
