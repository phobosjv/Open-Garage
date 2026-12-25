import { useId } from 'react'

import styles from './explore.module.css'
import { WHOSE_NAMES, type Whose } from './whose'

interface WhoseFieldProps {
  value: Whose
  onChange: (whose: Whose) => void
}

/** Se aplica al momento, sin botón. */
export function WhoseField({ value, onChange }: WhoseFieldProps) {
  const name = useId()
  return (
    <fieldset className={styles.whose}>
      <legend>De quién</legend>
      <div className={styles.options}>
        {(Object.keys(WHOSE_NAMES) as Whose[]).map((whose) => (
          <label key={whose}>
            <input
              type="radio"
              name={name}
              checked={whose === value}
              onChange={() => onChange(whose)}
            />
            {WHOSE_NAMES[whose]}
          </label>
        ))}
      </div>
    </fieldset>
  )
}
