import { expect, test } from 'vitest'

import { actionText, byText, type AdminAction } from './admin-actions'
import { dayOf } from './dates'

const AT = '2026-12-31T15:31:30Z'

function anAction(changes: Partial<AdminAction> = {}): AdminAction {
  return {
    id: 'accion-1',
    occurred_at: AT,
    action: 'jobs.retried',
    actor: 'javier',
    target: null,
    target_gone: false,
    ...changes,
  }
}

test.each([
  ['workshop.created', 'Taller Sur', 'Creó el taller «Taller Sur»'],
  ['workshop.renamed', 'Taller Sur', 'Cambió el nombre del taller «Taller Sur»'],
  ['workshop.deactivated', 'Taller Sur', 'Desactivó el taller «Taller Sur»'],
  ['workshop.reactivated', 'Taller Sur', 'Reactivó el taller «Taller Sur»'],
  ['account.password_reset', 'paco', 'Restableció la contraseña de «paco»'],
  ['account.made_admin', 'paco', 'Hizo administrador a «paco»'],
  ['category.created', 'Frenos', 'Creó la categoría «Frenos»'],
  ['category.renamed', 'Frenos', 'Cambió el nombre de la categoría «Frenos»'],
  ['category.moved', 'Frenos', 'Movió la categoría «Frenos»'],
  ['category.deleted', null, 'Borró una categoría'],
  [
    'vehicle_model.updated',
    'SEAT Ibiza, 1999 a 2002',
    'Corrigió el modelo «SEAT Ibiza, 1999 a 2002»',
  ],
  ['vehicle_model.deleted', null, 'Borró un modelo'],
  ['document_settings.changed', null, 'Cambió el tamaño máximo de un documento'],
  ['installation.renamed', null, 'Cambió el nombre de la aplicación'],
  ['installation.logo_set', null, 'Puso otro logo'],
  ['installation.logo_removed', null, 'Volvió al logo de Open Garage'],
  ['jobs.retried', null, 'Reintentó los documentos que fallaron'],
  ['backup.exported', '2026-12-31 03:00', 'Exportó la copia del 2026-12-31 03:00'],
  [
    'backup.downloaded',
    '2026-12-31 03:00',
    'Descargó la exportación de la copia del 2026-12-31 03:00',
  ],
  ['backup.imported', '2026-12-31 03:00', 'Importó la copia del 2026-12-31 03:00'],
  ['backup.fetched', '2026-12-31 03:00', 'Trajo del destino la copia del 2026-12-31 03:00'],
  ['backup.restored', '2026-12-31 03:00', 'Restauró la copia del 2026-12-31 03:00'],
  ['backup.destination_connected', 's3: s3.example.com', 'Conectó el destino s3: s3.example.com'],
  [
    'backup.destination_disconnected',
    'sftp: nas.example.com',
    'Desconectó el destino sftp: nas.example.com',
  ],
])('AC-005: %s', (action, target, text) => {
  expect(actionText(anAction({ action, target }))).toBe(text)
})

test('AC-107: lo que ya no existe lo dice, salvo lo borrado, que ya lo dice la frase', () => {
  const gone = { target: null, target_gone: true }
  expect(actionText(anAction({ action: 'workshop.renamed', ...gone }))).toBe(
    'Cambió el nombre del taller (ya no existe)',
  )
  expect(actionText(anAction({ action: 'category.deleted', ...gone }))).toBe('Borró una categoría')
  expect(actionText(anAction({ action: 'vehicle_model.deleted', ...gone }))).toBe('Borró un modelo')
})

test('sin nombre, y no porque ya no exista, la frase acaba antes', () => {
  expect(actionText(anAction({ action: 'backup.exported' }))).toBe('Exportó la copia')
  expect(actionText(anAction({ action: 'backup.destination_disconnected' }))).toBe(
    'Desconectó el destino',
  )
})

test('una acción que la web no conoce sale con su nombre tal cual', () => {
  expect(actionText(anAction({ action: 'backup.renamed' }))).toBe('backup.renamed')
  expect(actionText(anAction({ action: 'backup.renamed', target: 'algo' }))).toBe(
    'backup.renamed «algo»',
  )
})

test('AC-108: quién y cuándo, con el año; lo hecho desde el servidor, «El servidor»', () => {
  const time = new Date(AT).toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })
  expect(byText(anAction())).toBe(`javier, el ${dayOf(AT)} a las ${time}`)
  expect(byText(anAction({ actor: null }))).toBe(`El servidor, el ${dayOf(AT)} a las ${time}`)
  expect(dayOf(AT)).toMatch(/de 2026$/)
})
