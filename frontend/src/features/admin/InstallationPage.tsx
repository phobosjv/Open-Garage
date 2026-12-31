import { useState } from 'react'

import { Button } from '../../components/Button'
import { DoneNotice, Notice } from '../../components/DoneNotice'
import { TextField } from '../../components/Field'
import { Form } from '../../components/Form'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import {
  installation,
  installationApi,
  installationOf,
  useInstallation,
} from '../../lib/installation'
import { useLoad } from '../../lib/use-load'
import styles from './installation.module.css'
import { LogoSection, type LogoDone } from './LogoSection'

/** Lo que tiene el servidor, aunque al abrir la web no llegara. Desde aquí se ve en todo. */
async function loadCurrent(signal: AbortSignal) {
  const current = installationOf(await installationApi.get(signal))
  installation.note(current)
  return current
}

type Done = 'renamed' | LogoDone

const DONE_TEXTS: Record<Done, string> = {
  renamed: 'Nombre guardado.',
  logo_set: 'Logo puesto.',
  logo_removed: 'Ha vuelto el logo de Open Garage.',
}

/** El nombre de la aplicación y su logo, de toda la instalación (ADR-0026). */
export function InstallationPage() {
  const { loaded } = useLoad(loadCurrent)
  // Cada vez, uno nuevo: repetir lo mismo también se anuncia.
  const [done, setDone] = useState<{ what: Done; turn: number } | null>(null)
  const finish = (what: Done) => setDone((last) => ({ what, turn: (last?.turn ?? 0) + 1 }))
  return (
    <Page title="Nombre y logo" parent="/administracion">
      <Loaded from={loaded}>
        {() => (
          <>
            <Notice>
              <p>Lo que pongas aquí lo ve cualquiera que abra la dirección, también sin entrar.</p>
            </Notice>
            {done && (
              <DoneNotice key={done.turn}>
                <p>{DONE_TEXTS[done.what]}</p>
              </DoneNotice>
            )}
            <NameSection onSaved={() => finish('renamed')} />
            <LogoSection onDone={finish} />
          </>
        )}
      </Loaded>
    </Page>
  )
}

function NameSection({ onSaved }: { onSaved: () => void }) {
  const { name } = useInstallation()
  const [text, setText] = useState(name)
  const save = async () => {
    const saved = installationOf(await installationApi.rename(text))
    installation.note(saved)
    setText(saved.name)
    onSaved()
  }
  return (
    <section className={styles.section} aria-labelledby="nombre">
      <h2 id="nombre">Nombre</h2>
      <Form fields={['name']} onSubmit={save}>
        {(isSending) => (
          <>
            <TextField
              label="Nombre de la aplicación"
              name="name"
              hint="Sale en la pestaña, en la pantalla de entrada y en las invitaciones."
              value={text}
              onChange={setText}
              maxLength={40}
              autoComplete="off"
              required
            />
            <Button type="submit" disabled={isSending}>
              {isSending ? 'Guardando…' : 'Guardar'}
            </Button>
          </>
        )}
      </Form>
    </section>
  )
}
