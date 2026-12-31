import { useInstallation } from '../lib/installation'
import styles from './AppBrand.module.css'
import { KeyTag } from './KeyTag'

/*
 * El logo nunca se anuncia: el nombre, escrito al lado o en el título, ya dice lo mismo (AC-403).
 */

/** El nombre de la aplicación, en grande, con el logo encima si lo hay. Antes de entrar. */
export function AppTitle() {
  const { name, logoUrl } = useInstallation()
  return (
    <span className={styles.title}>
      {logoUrl && <img className={styles.big} src={logoUrl} alt="" />}
      <KeyTag size="big">{name}</KeyTag>
    </span>
  )
}

/** El logo, pequeño, en la cabecera de cada pantalla. Sin logo, nada. */
export function AppLogo() {
  const { logoUrl } = useInstallation()
  return logoUrl ? <img className={styles.small} src={logoUrl} alt="" /> : null
}
