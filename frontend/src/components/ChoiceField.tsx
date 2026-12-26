import { useId } from 'react'

import styles from './ChoiceField.module.css'

interface Choice {
  name: string
  /** Qué supone elegirla. */
  hint: string
}

interface ChoiceFieldProps<Value extends string> {
  label: string
  /** Lo que hay que saber de la elección, sea cual sea. */
  hint: string
  options: Readonly<Record<Value, Choice>>
  value: Value
  onChange: (value: Value) => void
}

/** Para elegir una entre pocas, con la explicación de todas a la vista. */
export function ChoiceField<Value extends string>(props: ChoiceFieldProps<Value>) {
  const { label, hint, options, value, onChange } = props
  const id = useId()
  return (
    <fieldset className={styles.field} aria-describedby={`${id}-hint`}>
      <legend>{label}</legend>
      <div className={styles.options}>
        {(Object.entries(options) as [Value, Choice][]).map(([key, choice]) => (
          <div key={key} className={styles.option}>
            <input
              type="radio"
              id={`${id}-${key}`}
              name={id}
              checked={key === value}
              aria-describedby={`${id}-${key}-hint`}
              onChange={() => onChange(key)}
            />
            <div className={styles.text}>
              <label htmlFor={`${id}-${key}`}>{choice.name}</label>
              <p id={`${id}-${key}-hint`}>{choice.hint}</p>
            </div>
          </div>
        ))}
      </div>
      <p id={`${id}-hint`} className={styles.hint}>
        {hint}
      </p>
    </fieldset>
  )
}
