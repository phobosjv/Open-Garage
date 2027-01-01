import { useCallback, useId, useState } from 'react'

import { Button } from '../../components/Button'
import { SelectField, TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import { toApiError } from '../../lib/api'
import { bindTo, type BoundField } from '../../lib/form-values'
import { useLoad } from '../../lib/use-load'
import {
  engineText,
  FUEL_NAMES,
  KIND_NAMES,
  modelsApi,
  modelTitle,
  type VehicleModel,
} from '../../lib/vehicles'
import { EMPTY_MODEL, modelRequestOf, type ModelDraft } from './model-draft'
import styles from './vehicles.module.css'

const FIELDS = Object.keys(EMPTY_MODEL)

interface ModelFormProps {
  draft: ModelDraft
  onChange: (draft: ModelDraft) => void
  onPick: (model: VehicleModel) => void
}

export function ModelForm({ draft, onChange, onPick }: ModelFormProps) {
  const [existing, setExisting] = useState<VehicleModel | null>(null)
  const create = async () => {
    setExisting(null)
    const body = modelRequestOf(draft)
    try {
      onPick(await modelsApi.create(body))
    } catch (cause) {
      const { existing_id: id } = toApiError(cause).details
      if (typeof id !== 'string') throw cause
      setExisting(await modelsApi.get(id))
    }
  }
  const change = (part: Partial<ModelDraft>) => onChange({ ...draft, ...part })

  return (
    <Form fields={FIELDS} onSubmit={create}>
      {(isSending) => (
        <>
          <p>Lo verán todos los talleres: no pongas matrículas ni datos de nadie.</p>
          <ModelFields draft={draft} onChange={change} />
          <EngineFields draft={draft} onChange={change} />
          {existing && <ExistingModel model={existing} onPick={() => onPick(existing)} />}
          <Button type="submit" disabled={isSending}>
            {isSending ? 'Creando…' : 'Crear modelo'}
          </Button>
        </>
      )}
    </Form>
  )
}

function ExistingModel({ model, onPick }: { model: VehicleModel; onPick: () => void }) {
  return (
    <div role="alert" className={styles.notice}>
      <p>Ese modelo ya existe:</p>
      <p className={styles.long}>
        <strong>{modelTitle(model)}</strong>
        <br />
        {engineText(model)}
      </p>
      <Button look="second" onClick={onPick}>
        Usar ese modelo
      </Button>
    </div>
  )
}

interface PartProps {
  draft: ModelDraft
  onChange: (part: Partial<ModelDraft>) => void
}

function ModelFields({ draft, onChange }: PartProps) {
  const bind = bindTo(draft, onChange)
  return (
    <>
      <SelectField label="Tipo" {...bind('kind')} options={KIND_NAMES} />
      <BrandField {...bind('brand')} />
      <TextField label="Modelo" {...bind('name')} autoComplete="off" required />
      <TextField label="Primer año" {...bind('year_from')} inputMode="numeric" required />
      <TextField
        label="Último año"
        {...bind('year_to')}
        hint="Vacío si se sigue fabricando o no lo sabes."
        inputMode="numeric"
      />
    </>
  )
}

/** Las marcas que ya hay salen como sugerencia, para que no se escriban de dos formas (VEH-R006). */
function BrandField(props: BoundField) {
  const id = useId()
  const { loaded } = useLoad(useCallback((signal: AbortSignal) => modelsApi.brands(signal), []))
  const brands = loaded.status === 'ready' ? loaded.data.items : []
  return (
    <>
      <TextField label="Marca" {...props} autoComplete="off" list={id} required />
      <datalist id={id}>
        {brands.map(({ name }) => (
          <option key={name} value={name} />
        ))}
      </datalist>
    </>
  )
}

function EngineFields({ draft, onChange }: PartProps) {
  const bind = bindTo(draft, onChange)
  return (
    <>
      <SelectField
        label="Combustible"
        {...bind('fuel')}
        options={FUEL_NAMES}
        placeholder="Elige uno"
      />
      {draft.fuel !== 'electric' && (
        <TextField
          label="Cilindrada"
          {...bind('displacement_cc')}
          hint="En centímetros cúbicos. Por ejemplo, 1896."
          inputMode="numeric"
        />
      )}
      <TextField
        label="Potencia"
        {...bind('power_cv')}
        hint="En caballos (CV)."
        inputMode="numeric"
      />
      <TextField
        label="Código de motor"
        {...bind('engine_code')}
        hint="Si lo sabes, basta con él. Si no, pon los datos de arriba."
        autoCapitalize="characters"
        autoComplete="off"
      />
    </>
  )
}
