import type { ReactNode } from 'react'

import buttons from './Button.module.css'
import styles from './FileButton.module.css'

interface FileButtonProps {
  look?: 'main' | 'second'
  /** Lo que ofrece el dispositivo. No garantiza nada: lo elegido se comprueba después. */
  accept: string
  /** En un móvil abre la cámara, y no la galería. */
  camera?: boolean
  onPick: (file: File) => void
  children: ReactNode
}

/**
 * Un botón para elegir un fichero. El campo está de verdad encima, transparente: así lo abre también
 * el teclado y lo anuncia un lector de pantalla.
 */
export function FileButton({ look = 'main', accept, camera, onPick, children }: FileButtonProps) {
  return (
    <label className={`${buttons[look]} ${styles.button}`}>
      {children}
      <input
        type="file"
        accept={accept}
        capture={camera ? 'environment' : undefined}
        onChange={({ currentTarget }) => {
          const file = currentTarget.files?.[0]
          // Vacío otra vez: si no, elegir de nuevo el mismo no avisaría.
          currentTarget.value = ''
          if (file) onPick(file)
        }}
      />
    </label>
  )
}
