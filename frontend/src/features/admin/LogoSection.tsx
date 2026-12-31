import { useState } from 'react'

import { AppTitle } from '../../components/AppBrand'
import { Button } from '../../components/Button'
import { ConfirmDialog } from '../../components/ConfirmDialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import { FileButton } from '../../components/FileButton'
import {
  installation,
  installationApi,
  installationOf,
  useInstallation,
} from '../../lib/installation'
import { logoPngOf } from '../../lib/logo-png'
import { useSending } from '../../lib/use-sending'
import styles from './installation.module.css'

export type LogoDone = 'logo_set' | 'logo_removed'

/** Lo que ofrece el dispositivo, también las fotos del móvil. Lo demás se rechaza al abrirlo. */
const LOGO_FILES = 'image/png,image/jpeg,image/webp'

/** Cómo queda el logo, y ponerlo, cambiarlo o quitarlo. Se ve en el acto en todas partes. */
export function LogoSection({ onDone }: { onDone: (what: LogoDone) => void }) {
  const { logoUrl, iconUrl } = useInstallation()
  const { isSending, error, send } = useSending()
  const [isRemoving, setRemoving] = useState(false)
  const put = async (file: File) => {
    const logo = await logoPngOf(file)
    installation.note(installationOf(await installationApi.putLogo(logo)))
    onDone('logo_set')
  }
  return (
    <section className={styles.section} aria-labelledby="logo">
      <h2 id="logo">Logo</h2>
      {error && <ErrorNotice error={error} />}
      {logoUrl && iconUrl ? (
        <Preview iconUrl={iconUrl} />
      ) : (
        <p>Sin logo. Vale un PNG, un JPG, un WebP o una foto del móvil.</p>
      )}
      <div className={styles.actions}>
        <FileButton accept={LOGO_FILES} onPick={(file) => void send(() => put(file))}>
          {logoUrl ? 'Cambiar logo' : 'Poner logo'}
        </FileButton>
        {logoUrl && (
          <Button look="second" onClick={() => setRemoving(true)}>
            Quitar logo
          </Button>
        )}
      </div>
      {isSending && <p role="status">Enviando el logo…</p>}
      {isRemoving && (
        <RemoveLogo onClose={() => setRemoving(false)} onRemoved={() => onDone('logo_removed')} />
      )}
    </section>
  )
}

interface RemoveLogoProps {
  onClose: () => void
  onRemoved: () => void
}

function RemoveLogo({ onClose, onRemoved }: RemoveLogoProps) {
  const remove = async () => {
    await installationApi.removeLogo()
    installation.note({ ...installation.read(), logoUrl: null, iconUrl: null })
    onClose()
    onRemoved()
  }
  return (
    <ConfirmDialog
      title="¿Quitar el logo?"
      keep="Dejarlo"
      action="Quitar logo"
      onConfirm={remove}
      onClose={onClose}
    >
      <p>La pantalla de entrada se queda sin imagen, y la pestaña vuelve al icono de siempre.</p>
    </ConfirmDialog>
  )
}

/** Como sale en la pantalla de entrada y en la pestaña. */
function Preview({ iconUrl }: { iconUrl: string }) {
  return (
    <div className={styles.previews}>
      <figure className={styles.entry}>
        <AppTitle />
        <figcaption>Al entrar</figcaption>
      </figure>
      <figure className={styles.icon}>
        <img src={iconUrl} alt="" width={32} height={32} />
        <figcaption>En la pestaña</figcaption>
      </figure>
    </div>
  )
}
