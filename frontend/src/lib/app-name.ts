import { useEffect } from 'react'

import { useInstallation } from './installation'

/**
 * El título de la pestaña: la pantalla y el nombre de la aplicación, el que haya puesto quien la
 * administra (ADM-R005). Ninguna pantalla lo escribe por su cuenta. En el inicio, solo el nombre.
 */
export function tabTitleOf(screen: string, appName: string): string {
  return screen === appName ? appName : `${screen} - ${appName}`
}

/** Pone el título de la pestaña, y lo cambia en el acto si cambia el nombre. */
export function useTabTitle(screen: string) {
  const { name } = useInstallation()
  useEffect(() => {
    document.title = tabTitleOf(screen, name)
  }, [screen, name])
}
