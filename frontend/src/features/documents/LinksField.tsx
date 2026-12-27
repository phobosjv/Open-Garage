import { useId, useRef, useState } from 'react'

import { BrandPicker } from '../../components/BrandPicker'
import { Button, IconButton } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { useFieldError } from '../../components/Form'
import { Icon } from '../../components/Icon'
import { KeyTag } from '../../components/KeyTag'
import { ModelSearch } from '../../components/ModelSearch'
import { VehiclePicker } from '../../components/VehiclePicker'
import { engineText, modelTitle, type VehicleModel } from '../../lib/vehicles'
import { without, type Links } from './document-draft'
import styles from './documents.module.css'

/** Lo que se está eligiendo, en una ventana. */
export type Picking = Kind | null
type Kind = 'brand' | 'model' | 'vehicle'

const ADD_NAMES: Record<Kind, string> = {
  brand: 'Añadir marca',
  model: 'Añadir modelo',
  vehicle: 'Añadir coche',
}

/** El campo de la API de cada uno, por si es el que falla. */
const FIELDS: Record<Kind, string> = { brand: 'brands', model: 'model_ids', vehicle: 'vehicle_ids' }

interface LinksFieldProps {
  links: Links
  onChange: (part: Partial<Links>) => void
  onPick: (what: Picking) => void
  /** En lo que comparte otro taller solo se eligen los coches propios. */
  onlyVehicles?: boolean
}

/** Para qué coches sirve: todos, unas marcas, unos modelos o unos coches (DOC-R002). */
export function LinksField({ links, onChange, onPick, onlyVehicles = false }: LinksFieldProps) {
  const id = useId()
  const add = useRef<HTMLDivElement>(null)
  const isGeneral = links.isGeneral && !onlyVehicles
  // Uno general ya sirve para todas las marcas y modelos, pero se puede unir a coches.
  const offered: Kind[] = onlyVehicles || isGeneral ? ['vehicle'] : ['brand', 'model', 'vehicle']
  const drop = (what: Kind, part: Partial<Links>) => {
    onChange(part)
    // El botón que se ha pulsado desaparece con lo que quitaba.
    add.current?.querySelector<HTMLElement>(`[data-adds="${what}"]`)?.focus()
  }
  return (
    <div
      role="group"
      aria-labelledby={id}
      aria-describedby={`${id}-notes`}
      className={styles.links}
    >
      <p id={id} className={styles.label}>
        Para qué coches sirve
      </p>
      {!onlyVehicles && <Everything isGeneral={isGeneral} onChange={onChange} />}
      <ChosenLinks
        links={onlyVehicles ? { ...links, brands: [], models: [] } : links}
        onDrop={drop}
      />
      <div ref={add} className={styles.add}>
        {offered.map((what) => (
          <AddButton key={what} what={what} onPick={onPick} />
        ))}
      </div>
      <Notes id={`${id}-notes`} onlyVehicles={onlyVehicles} />
    </div>
  )
}

/** Marcarla quita las marcas y los modelos: ya sirve para todos. Los coches se quedan. */
function Everything({
  isGeneral,
  onChange,
}: {
  isGeneral: boolean
  onChange: (part: Partial<Links>) => void
}) {
  const problem = useFieldError('is_general')
  return (
    <label className={styles.everything}>
      <input
        type="checkbox"
        checked={isGeneral}
        aria-invalid={Boolean(problem)}
        onChange={(event) =>
          onChange(
            event.target.checked
              ? { isGeneral: true, brands: [], models: [] }
              : { isGeneral: false },
          )
        }
      />
      Todos los coches
    </label>
  )
}

function AddButton({ what, onPick }: { what: Kind; onPick: (what: Kind) => void }) {
  const problem = useFieldError(FIELDS[what])
  return (
    <Button
      look="action"
      data-adds={what}
      data-invalid={Boolean(problem)}
      onClick={() => onPick(what)}
    >
      <Icon name="plus" />
      {ADD_NAMES[what]}
    </Button>
  )
}

function Notes({ id, onlyVehicles }: { id: string; onlyVehicles: boolean }) {
  const problem = [
    useFieldError('is_general'),
    useFieldError('brands'),
    useFieldError('model_ids'),
    useFieldError('vehicle_ids'),
  ].find(Boolean)
  return (
    <div id={id} className={styles.notes}>
      {problem && <p className={styles.problem}>{problem}</p>}
      {!onlyVehicles && (
        <p>
          Una marca vale para todos sus coches, y un modelo, para todos los iguales. Lo que sirve
          para todos es un documento general.
        </p>
      )}
    </div>
  )
}

interface ChosenLinksProps {
  links: Links
  onDrop: (what: Kind, part: Partial<Links>) => void
}

function ChosenLinks({ links, onDrop }: ChosenLinksProps) {
  const { brands, models, vehicles } = links
  return (
    <ul role="list">
      {brands.map((brand) => (
        <li key={brand}>
          <BrandName brand={brand} />
          <DropButton
            name={brand}
            onClick={() => onDrop('brand', { brands: brands.filter((one) => one !== brand) })}
          />
        </li>
      ))}
      {models.map((model) => (
        <li key={model.id}>
          <ModelName model={model} />
          <DropButton
            name={modelTitle(model)}
            onClick={() => onDrop('model', { models: without(models, [model]) })}
          />
        </li>
      ))}
      {vehicles.map((vehicle) => (
        <li key={vehicle.id}>
          <KeyTag>{vehicle.alias}</KeyTag>
          <DropButton
            name={vehicle.alias}
            onClick={() => onDrop('vehicle', { vehicles: without(vehicles, [vehicle]) })}
          />
        </li>
      ))}
    </ul>
  )
}

function DropButton({ name, onClick }: { name: string; onClick: () => void }) {
  return <IconButton icon="close" label={`Quitar ${name}`} onClick={onClick} />
}

export function BrandName({ brand }: { brand: string }) {
  return (
    <p className={styles.model}>
      {brand}
      <span>Todos sus coches</span>
    </p>
  )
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
  const chosen = (part: Partial<Links>) => {
    onChange(part)
    onClose()
  }
  if (picking === null) return null
  if (picking === 'brand') {
    const others = (brand: string) => links.brands.filter((one) => one !== brand)
    return (
      <BrandPicker
        onClose={onClose}
        onPick={(brand) => chosen({ brands: [...others(brand), brand] })}
      />
    )
  }
  if (picking === 'vehicle') {
    return (
      <VehiclePicker
        onClose={onClose}
        onPick={(vehicle) => chosen({ vehicles: [...without(links.vehicles, [vehicle]), vehicle] })}
      />
    )
  }
  return (
    <Dialog title="Elige el modelo" onClose={onClose}>
      <ModelSearch
        text={text}
        onChange={setText}
        onPick={(model) => chosen({ models: [...without(links.models, [model]), model] })}
      />
    </Dialog>
  )
}
