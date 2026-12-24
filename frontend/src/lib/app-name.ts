/**
 * El nombre de la aplicación. Lo podrá cambiar quien la administra (E11): por eso ninguna pantalla lo
 * escribe por su cuenta. También está en `index.html` y en el manifiesto, que se leen antes que esto.
 */
export const APP_NAME = 'Open Garage'

/** El título de la pestaña. */
export function tabTitleOf(screen: string): string {
  return screen === APP_NAME ? APP_NAME : `${screen} - ${APP_NAME}`
}
