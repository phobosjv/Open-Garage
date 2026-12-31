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
  OPEN_GARAGE_ICON,
  useInstallation,
} from '../../lib/installation'
import { logoPngOf } from '../../lib/logo-png'
import { useSending } from '../../lib/use-sending'
import styles from './installation.module.css'

export type LogoDone = 'logo_set' | 'logo_removed'

/** Lo que ofrece el dispositivo, también las fotos del móvil. Lo demás se rechaza al abrirlo. */
const LOGO_FILES = 'image/png,image/jpeg,image/webp'

/**
 * Cómo queda el logo, y poner otro o volver al de Open Garage (ADR-0027). Se ve en el acto en todas
 * partes.
 */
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
      {!logoUrl && (
        <p>
          Es el de Open Garage. Puedes poner otro: vale un PNG, un JPG, un WebP o una foto del
          móvil.
        </p>
      )}
      <Preview iconUrl={iconUrl ?? OPEN_GARAGE_ICON} />
      <div className={styles.actions}>
        <FileButton accept={LOGO_FILES} onPick={(file) => void send(() => put(file))}>
          {logoUrl ? 'Cambiar logo' : 'Poner otro logo'}
        </FileButton>
        {logoUrl && (
          <Button look="second" onClick={() => setRemoving(true)}>
            Volver al de Open Garage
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
      title="¿Volver al logo de Open Garage?"
      keep="Dejarlo"
      action="Volver al de Open Garage"
      onConfirm={remove}
      onClose={onClose}
    >
      <p>La entrada, la cabecera y la pestaña vuelven al logo de Open Garage.</p>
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
