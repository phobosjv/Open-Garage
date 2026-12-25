import { useState } from 'react'

import { Button } from '../../components/Button'
import { PasswordField, TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import { useSession } from '../../lib/session'

const FIELDS = ['username', 'password']

/** `knownUsername`: el de la sesión que ha terminado, para no tener que escribirlo. */
export function SignInForm({ knownUsername = '' }: { knownUsername?: string }) {
  const { actions } = useSession()
  const [username, setUsername] = useState(knownUsername)
  const [password, setPassword] = useState('')

  return (
    <Form fields={FIELDS} onSubmit={() => actions.signIn(username, password)}>
      {(isSending) => (
        <>
          <TextField
            label="Usuario"
            name="username"
            value={username}
            onChange={setUsername}
            autoComplete="username"
            autoCapitalize="none"
            autoCorrect="off"
            spellCheck={false}
            required
          />
          <PasswordField
            label="Contraseña"
            name="password"
            value={password}
            onChange={setPassword}
            autoComplete="current-password"
            required
            // En la ventana que pide volver a entrar, el usuario ya está puesto.
            data-first
          />
          <Button type="submit" disabled={isSending}>
            {isSending ? 'Entrando…' : 'Entrar'}
          </Button>
        </>
      )}
    </Form>
  )
}
