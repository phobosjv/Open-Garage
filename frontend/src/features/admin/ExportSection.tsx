import { FileLink } from '../../components/Button'
import { Loaded } from '../../components/Loaded'
import { Row, Rows } from '../../components/Rows'
import { EXPORT_FILE_URL, spaceText, type CurrentExport } from '../../lib/backups'
import { dayAndTimeOf } from '../../lib/dates'
import type { Load } from '../../lib/use-load'
import styles from './backups.module.css'

/** La última exportación, para descargarla mientras no caduque. `null` si no hay ninguna. */
export function ExportSection({ current }: { current: Load<CurrentExport | null> }) {
  return (
    <section className={styles.section}>
      <h2>Exportación</h2>
      <Loaded from={current}>
        {(data) =>
          data === null ? (
            <p>Ninguna todavía. Pulsa «Exportar» en una copia de la lista.</p>
          ) : (
            <ExportReady current={data} />
          )
        }
      </Loaded>
    </section>
  )
}

function ExportReady({ current: { label, bytes, expires_at } }: { current: CurrentExport }) {
  const note = `Cifrada, ${spaceText(bytes)}. Se puede descargar hasta el ${dayAndTimeOf(expires_at)}`
  return (
    <>
      <Rows>
        <Row title={label} note={note}>
          <div>
            <FileLink look="action" href={EXPORT_FILE_URL} isDownload>
              Descargar
            </FileLink>
          </div>
        </Row>
      </Rows>
      <p className={styles.notes}>
        Guárdala fuera de este servidor. Para abrirla hace falta la clave de cifrado, que no va
        dentro.
      </p>
    </>
  )
}
