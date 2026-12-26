import { useRef, useState } from 'react'

import { Button } from '../../components/Button'
import { PickField, TextArea, TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import { bindTo } from '../../lib/form-values'
import { engineText, modelTitle, type Vehicle } from '../../lib/vehicles'
import { CustomerPicker } from './CustomerPicker'
import { ModelPicker } from './ModelPicker'
import { EMPTY_VEHICLE, isSameDraft, type VehicleDraft } from './vehicle-draft'

const FIELDS = [...Object.keys(EMPTY_VEHICLE), 'model_id', 'customer_id']

/** Lo que se está eligiendo, en una ventana. */
type Picking = 'model' | 'customer' | null

interface VehicleFormProps {
  initial: VehicleDraft
  onSave: (draft: VehicleDraft) => Promise<Vehicle>
  /** Ya guardado: a dónde ir. */
  onSaved: (vehicle: Vehicle) => void
}

export function VehicleForm({ initial, onSave, onSaved }: VehicleFormProps) {
  const [draft, setDraft] = useState(initial)
  const [picking, setPicking] = useState<Picking>(null)
  const isSaved = useRef(false)
  const change = (part: Partial<VehicleDraft>) => setDraft({ ...draft, ...part })
  const save = async () => {
    const vehicle = await onSave(draft)
    isSaved.current = true
    onSaved(vehicle)
  }
  const pick = (part: Partial<VehicleDraft>) => {
    change(part)
    setPicking(null)
  }

  // La ventana va fuera: lleva su propio formulario, y uno dentro de otro no funciona.
  return (
    <>
      <Form fields={FIELDS} onSubmit={save}>
        {(isSending) => (
          <>
            <MainFields draft={draft} onChange={change} onPick={() => setPicking('model')} />
            <OtherFields draft={draft} onChange={change} onPick={() => setPicking('customer')} />
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Guardando…' : 'Guardar'}
            </Button>
          </>
        )}
      </Form>
      <Picker picking={picking} draft={draft} onPick={pick} onClose={() => setPicking(null)} />
      <UnsavedChanges hasChanges={() => !isSaved.current && !isSameDraft(draft, initial)} />
    </>
  )
}

interface PickerProps {
  picking: Picking
  draft: VehicleDraft
  onPick: (part: Partial<VehicleDraft>) => void
  onClose: () => void
}

function Picker({ picking, draft, onPick, onClose }: PickerProps) {
  if (picking === null) return null
  if (picking === 'model') {
    return <ModelPicker onPick={(model) => onPick({ model })} onClose={onClose} />
  }
  const hasOne = draft.customer !== null
  return (
    <CustomerPicker hasOne={hasOne} onPick={(customer) => onPick({ customer })} onClose={onClose} />
  )
}

interface PartProps {
  draft: VehicleDraft
  onChange: (part: Partial<VehicleDraft>) => void
  /** Abre la ventana para elegir su modelo o su cliente. */
  onPick: () => void
}

function MainFields({ draft, onChange, onPick }: PartProps) {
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

function OtherFields({ draft, onChange, onPick }: PartProps) {
  const bind = bindTo(draft, onChange)
  return (
    <>
      <h2>Lo demás es opcional</h2>
      <TextField label="Matrícula" {...bind('plate')} {...AS_IS} />
      <PickField
        label="Cliente"
        name="customer_id"
        value={draft.customer && draft.customer.name}
        placeholder="Elige de quién es"
        onPick={onPick}
      />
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
