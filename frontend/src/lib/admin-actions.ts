import { request } from './api'
import type { AdminActionResponse } from './api-types'
import { dayOf } from './dates'
import type { Page } from './use-pages'

export type AdminAction = AdminActionResponse

interface PageQuery {
  limit: number
  offset: number
}

/** Lo que se ha hecho en la administración, lo más reciente primero. Solo se lee (SYS-R009). */
export const adminActionsApi = {
  list: (query: PageQuery, signal?: AbortSignal) =>
    request<Page<AdminAction>>('GET', '/admin-actions', { query: { ...query }, signal }),
}

type Wording = (target: string | null) => string

/** «Creó el taller «Taller Sur»». Sin nombre, la frase acaba antes. */
const named =
  (base: string): Wording =>
  (target) =>
    target === null ? base : `${base} «${target}»`

/** «Restauró la copia del 2026-12-31 03:00», «Conectó el destino s3: …». */
const joined =
  (base: string, join: string): Wording =>
  (target) =>
    target === null ? base : `${base}${join}${target}`

const fixed =
  (text: string): Wording =>
  () =>
    text

/** La tabla de system_contracts.md, «Registro de administración». */
const WORDINGS: Record<string, Wording> = {
  'workshop.created': named('Creó el taller'),
  'workshop.renamed': named('Cambió el nombre del taller'),
  'workshop.deactivated': named('Desactivó el taller'),
  'workshop.reactivated': named('Reactivó el taller'),
  'account.password_reset': named('Restableció la contraseña de'),
  'account.made_admin': named('Hizo administrador a'),
  'category.created': named('Creó la categoría'),
  'category.renamed': named('Cambió el nombre de la categoría'),
  'category.moved': named('Movió la categoría'),
  'category.deleted': fixed('Borró una categoría'),
  'vehicle_model.updated': named('Corrigió el modelo'),
  'vehicle_model.deleted': fixed('Borró un modelo'),
  'document_settings.changed': fixed('Cambió el tamaño máximo de un documento'),
  'installation.renamed': fixed('Cambió el nombre de la aplicación'),
  'installation.logo_set': fixed('Puso otro logo'),
  'installation.logo_removed': fixed('Volvió al logo de Open Garage'),
  'jobs.retried': fixed('Reintentó los documentos que fallaron'),
  'backup.exported': joined('Exportó la copia', ' del '),
  'backup.downloaded': joined('Descargó la exportación de la copia', ' del '),
  'backup.imported': joined('Importó la copia', ' del '),
  'backup.fetched': joined('Trajo del destino la copia', ' del '),
  'backup.restored': joined('Restauró la copia', ' del '),
  'backup.destination_connected': joined('Conectó el destino', ' '),
  'backup.destination_disconnected': joined('Desconectó el destino', ' '),
}

/** Lo borrado ya no existe, y la frase ya lo dice: no se repite. */
const DELETIONS = new Set(['category.deleted', 'vehicle_model.deleted'])

/** Qué hizo y sobre qué, con el nombre de ahora. Una acción que no conoce, con su nombre tal cual. */
export function actionText({ action, target, target_gone }: AdminAction): string {
  const wording = WORDINGS[action] ?? named(action)
  const gone = target_gone && !DELETIONS.has(action) ? ' (ya no existe)' : ''
  return `${wording(target)}${gone}`
}

/** «javier, el 31 de diciembre de 2026 a las 16:31», en la hora del dispositivo. */
export function byText({ actor, occurred_at }: AdminAction): string {
  const time = new Date(occurred_at).toLocaleTimeString('es-ES', {
    hour: '2-digit',
    minute: '2-digit',
  })
  // Con el año: el registro no se borra, y abarca varios.
  return `${actor ?? 'El servidor'}, el ${dayOf(occurred_at)} a las ${time}`
}
