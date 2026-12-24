import { Button } from '../components/Button'
import { reloadAt } from './SessionProvider'
import styles from './StartPage.module.css'

/** Si falla la propia web. Sin esto quedaría la pantalla en blanco (WEB-R005). */
export function CrashPage() {
  return (
    <main className={styles.start} role="alert">
      <h1>Algo ha fallado</h1>
      <p>La página no se ha podido mostrar. Lo que ya estaba guardado sigue en el servidor.</p>
      <Button onClick={reloadAt.start}>Volver al inicio</Button>
    </main>
  )
}
