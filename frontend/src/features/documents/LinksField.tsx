import { useId, useRef, useState } from 'react'

import { Button, IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { useFieldError } from '../../components/Form'
import { Icon } from '../../components/Icon'
import { KeyTag } from '../../components/KeyTag'
import { ModelSearch } from '../../components/ModelSearch'
import { VehiclePicker } from '../../components/VehiclePicker'
import { engineText, modelTitle, type VehicleModel } from '../../lib/vehicles'
import { without, type Item, type Links } from './document-draft'
import styles from './documents.module.css'

/** Lo que se está eligiendo, en una ventana. */
export type Picking = 'vehicle' | 'model' | null

interface LinksFieldProps {
  links: Links
  onChange: (part: Partial<Links>) => void
  onPick: (what: Picking) => void
  /** En lo que comparte otro taller solo se eligen los coches propios. */
  onlyVehicles?: boolean
}

/** Para qué coches y modelos sirve, o para ninguno (DOC-R002). */
export function LinksField({ links, onChange, onPick, onlyVehicles = false }: LinksFieldProps) {
  const { vehicles, models } = links
  const id = useId()
  const add = useRef<HTMLDivElement>(null)
  const problem = [useFieldError('vehicle_ids'), useFieldError('model_ids')].find(Boolean)
  const drop = (item: Item) => {
    onChange({ vehicles: without(vehicles, [item]), models: without(models, [item]) })
    // El botón que se ha pulsado desaparece con lo que quitaba.
    add.current?.querySelector('button')?.focus()
  }
  return (
    <div
      role="group"
      aria-labelledby={id}
      aria-describedby={`${id}-notes`}
      className={styles.links}
    >
      <p id={id} className={styles.label}>
        Para qué coche
      </p>
      <ChosenLinks vehicles={vehicles} models={onlyVehicles ? [] : models} onDrop={drop} />
      <div ref={add} className={styles.add}>
        <Button look="action" data-invalid={Boolean(problem)} onClick={() => onPick('vehicle')}>
          <Icon name="plus" />
          Añadir coche
        </Button>
        {!onlyVehicles && (
          <Button look="action" onClick={() => onPick('model')}>
            <Icon name="plus" />
            Añadir modelo
          </Button>
        )}
      </div>
      <Notes id={`${id}-notes`} problem={problem} onlyVehicles={onlyVehicles} />
    </div>
  )
}

function Notes({
  id,
  problem,
  onlyVehicles,
}: {
  id: string
  problem?: string | null
  onlyVehicles: boolean
}) {
  return (
    <div id={id} className={styles.notes}>
      {problem && <p className={styles.problem}>{problem}</p>}
      {!onlyVehicles && (
        <p>Un modelo vale para todos los coches iguales. Sin nada, es un documento general.</p>
      )}
    </div>
  )
}

function ChosenLinks({ vehicles, models, onDrop }: Links & { onDrop: (item: Item) => void }) {
  return (
    <ul role="list">
      {vehicles.map((vehicle) => (
        <li key={vehicle.id}>
          <KeyTag>{vehicle.alias}</KeyTag>
          <DropButton name={vehicle.alias} onClick={() => onDrop(vehicle)} />
        </li>
      ))}
      {models.map((model) => (
        <li key={model.id}>
          <ModelName model={model} />
          <DropButton name={modelTitle(model)} onClick={() => onDrop(model)} />
        </li>
      ))}
    </ul>
  )
}

function DropButton({ name, onClick }: { name: string; onClick: () => void }) {
  return <IconButton icon="close" label={`Quitar ${name}`} onClick={onClick} />
}

export function ModelName({ model }: { model: VehicleModel }) {
  return (
    <p className={styles.model}>
      {modelTitle(model)}
      <span>{engineText(model)}</span>
    </p>
  )
}

interface LinkPickerProps {
  picking: Picking
  links: Links
  onChange: (part: Partial<Links>) => void
  onClose: () => void
}

/** Las ventanas para elegir. Van fuera del formulario: dentro, la tecla de buscar lo enviaría. */
export function LinkPicker({ picking, links, onChange, onClose }: LinkPickerProps) {
  const [text, setText] = useState('')
  if (picking === null) return null
  if (picking === 'vehicle') {
    return (
      <VehiclePicker
        onClose={onClose}
        onPick={(vehicle) => {
          onChange({ vehicles: [...without(links.vehicles, [vehicle]), vehicle] })
          onClose()
        }}
      />
    )
  }
  return (
    <Dialog title="Elige el modelo" onClose={onClose}>
      <ModelSearch
        text={text}
        onChange={setText}
        onPick={(model) => {
          onChange({ models: [...without(links.models, [model]), model] })
          onClose()
        }}
      />
    </Dialog>
  )
}
