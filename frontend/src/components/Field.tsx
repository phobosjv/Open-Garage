import {
  useId,
  useState,
  type InputHTMLAttributes,
  type ReactNode,
  type TextareaHTMLAttributes,
} from 'react'

import { IconButton } from './Button'
import styles from './Field.module.css'
import { useFieldError } from './Form'
import { Icon } from './Icon'

interface FieldProps {
  label: string
  /** El que usa la API: así el fallo sale en su sitio. */
  name: string
  hint?: string
}

interface ValueProps extends FieldProps {
  value: string
  onChange: (value: string) => void
}

type Native<Attributes> = Omit<Attributes, 'className' | 'id' | keyof ValueProps>

/** Lo común a todos: el nombre, el recuadro, la ayuda y el fallo, unidos para un lector de pantalla. */
function useField({ name, hint }: FieldProps) {
  const id = useId()
  const error = useFieldError(name)
  const isDescribed = Boolean(hint) || error !== null
  return {
    id,
    error,
    hint,
    control: {
      id,
      name,
      'aria-invalid': error !== null,
      'aria-describedby': isDescribed ? `${id}-notes` : undefined,
    },
  }
}

interface FrameProps extends Pick<ReturnType<typeof useField>, 'id' | 'error' | 'hint'> {
  label: string
  children: ReactNode
}

function Frame({ id, label, error, hint, children }: FrameProps) {
  return (
    <div className={styles.field}>
      <label id={`${id}-label`} htmlFor={id}>
        {label}
      </label>
      <div className={error === null ? styles.box : `${styles.box} ${styles.wrong}`}>
        {children}
      </div>
      <div id={`${id}-notes`} className={styles.notes}>
        {error !== null && <p className={styles.error}>{error}</p>}
        {hint && <p>{hint}</p>}
      </div>
    </div>
  )
}

interface TextFieldProps extends ValueProps, Native<InputHTMLAttributes<HTMLInputElement>> {
  /** Un botón dentro del campo. */
  button?: ReactNode
}

export function TextField({ label, name, hint, onChange, button, ...rest }: TextFieldProps) {
  const { control, ...frame } = useField({ label, name, hint })
  return (
    <Frame {...frame} label={label}>
      <input {...control} onChange={(event) => onChange(event.target.value)} {...rest} />
      {button}
    </Frame>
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

type TextAreaProps = ValueProps & Native<TextareaHTMLAttributes<HTMLTextAreaElement>>

export function TextArea({ label, name, hint, onChange, ...rest }: TextAreaProps) {
  const { control, ...frame } = useField({ label, name, hint })
  return (
    <Frame {...frame} label={label}>
      <textarea
        {...control}
        rows={4}
        onChange={(event) => onChange(event.target.value)}
        {...rest}
      />
    </Frame>
  )
}

interface SelectFieldProps extends ValueProps {
  /** Lo que se guarda y cómo se llama. */
  options: Readonly<Record<string, string>>
  /** Sin nada elegido, lo que se lee. Hay que elegir algo para enviar el formulario. */
  placeholder?: string
  /** Si vale no elegir nada. Entonces `options` lleva cómo se llama eso, con la clave vacía. */
  isOptional?: boolean
}

export function SelectField(props: SelectFieldProps) {
  const { label, value, onChange, options, placeholder, isOptional = false } = props
  const { control, ...frame } = useField(props)
  return (
    <Frame {...frame} label={label}>
      <select
        {...control}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        required={!isOptional}
      >
        {placeholder && (
          <option value="" disabled>
            {placeholder}
          </option>
        )}
        {Object.entries(options).map(([key, name]) => (
          <option key={key} value={key}>
            {name}
          </option>
        ))}
      </select>
      <Icon name="chevron" />
    </Frame>
  )
}

interface PickFieldProps extends FieldProps {
  /** Lo elegido, o `null`. */
  value: string | null
  placeholder: string
  onPick: () => void
}

/** Un campo que no se escribe: al pulsarlo se abre una ventana para elegir. */
export function PickField(props: PickFieldProps) {
  const { label, value, placeholder, onPick } = props
  const { control, error, ...frame } = useField(props)
  return (
    <Frame {...frame} error={error} label={label}>
      <button
        type="button"
        className={styles.pick}
        id={control.id}
        data-invalid={error !== null}
        aria-describedby={control['aria-describedby']}
        aria-labelledby={`${control.id}-label ${control.id}`}
        aria-haspopup="dialog"
        onClick={(event) => {
          // Safari no da el foco a un botón al tocarlo, y la ventana lo devuelve a quien lo tenía.
          event.currentTarget.focus()
          onPick()
        }}
      >
        {value ?? <span className={styles.placeholder}>{placeholder}</span>}
      </button>
      <Icon name="chevron" />
    </Frame>
  )
}
