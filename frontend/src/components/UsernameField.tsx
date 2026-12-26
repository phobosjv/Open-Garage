import type { BoundField } from '../lib/form-values'
import { TextField } from './Field'

/** El nombre de usuario de una cuenta nueva. Si vale o está ocupado, lo dice el servidor. */
export function UsernameField({ label, ...field }: BoundField & { label: string }) {
  return (
    <TextField
      {...field}
      label={label}
      hint="Con el que entrará. De 3 a 32 letras sin tilde ni ñ, números, puntos o guiones."
      autoCapitalize="none"
      autoComplete="off"
      autoCorrect="off"
      spellCheck={false}
      required
    />
  )
}
