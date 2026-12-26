import { useState } from 'react'

import { Button, IconButton } from '../../components/Button'
import { KeyTag } from '../../components/KeyTag'
import { Switch } from '../../components/Switch'
import { VehiclePicker } from '../../components/VehiclePicker'
import type { Criteria } from '../../lib/search'
import styles from './search.module.css'

interface SearchOptionsProps {
  criteria: Criteria
  onChange: (changes: Partial<Criteria>) => void
}

/** Para qué coche y dónde se busca. Al cambiar algo, se busca otra vez. */
export function SearchOptions({ criteria, onChange }: SearchOptionsProps) {
  const { vehicle, inText } = criteria
  const [isPicking, setPicking] = useState(false)
  return (
    <div className={styles.options}>
      {vehicle ? (
        <div className={styles.chosen}>
          <span className={styles.quiet}>Para</span>
          <KeyTag>{vehicle.alias}</KeyTag>
          <IconButton
            icon="close"
            label={`Quitar ${vehicle.alias}`}
            onClick={() => onChange({ vehicle: null })}
          />
        </div>
      ) : (
        <Button look="shortcut" onClick={() => setPicking(true)}>
          Buscar para un coche
        </Button>
      )}
      <Switch
        label="Buscar dentro de los documentos"
        isOn={inText}
        onChange={(isOn) => onChange({ inText: isOn })}
      />
      {isPicking && (
        <VehiclePicker
          onClose={() => setPicking(false)}
          onPick={({ id, alias }) => {
            setPicking(false)
            onChange({ vehicle: { id, alias } })
          }}
        />
      )}
    </div>
  )
}
