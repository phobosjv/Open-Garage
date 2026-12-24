import { useId, useState, type InputHTMLAttributes, type ReactNode } from 'react'

import { IconButton } from './Button'
import styles from './Field.module.css'
import { useFieldError } from './Form'

interface TextFieldProps extends Omit<
  InputHTMLAttributes<HTMLInputElement>,
  'className' | 'id' | 'onChange' | 'value'
> {
  label: string
  /** El que usa la API: así el fallo sale en su sitio. */
  name: string
  value: string
  onChange: (value: string) => void
  hint?: string
  /** Un botón dentro del campo. */
  button?: ReactNode
}

export function TextField({ label, name, onChange, hint, button, ...rest }: TextFieldProps) {
  const id = useId()
  const error = useFieldError(name)
  const isDescribed = Boolean(hint) || error !== null

  return (
    <div className={styles.field}>
      <label htmlFor={id}>{label}</label>
      <div className={error === null ? styles.box : `${styles.box} ${styles.wrong}`}>
        <input
          id={id}
          name={name}
          onChange={(event) => onChange(event.target.value)}
          aria-invalid={error !== null}
          aria-describedby={isDescribed ? `${id}-notes` : undefined}
          {...rest}
        />
        {button}
      </div>
      <div id={`${id}-notes`} className={styles.notes}>
        {error !== null && <p className={styles.error}>{error}</p>}
        {hint && <p>{hint}</p>}
      </div>
    </div>
  )
}

type PasswordFieldProps = Omit<TextFieldProps, 'type' | 'button'>

export function PasswordField(props: PasswordFieldProps) {
  const [isShown, setShown] = useState(false)
  return (
    <TextField
      {...props}
      type={isShown ? 'text' : 'password'}
      autoCapitalize="none"
      autoCorrect="off"
      spellCheck={false}
      button={
        <IconButton
          icon="eye"
          label="Ver la contraseña"
          aria-pressed={isShown}
          onClick={() => setShown(!isShown)}
        />
      }
    />
  )
}
