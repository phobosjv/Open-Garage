import { expect, test } from 'vitest'

import { dayAndTimeOf } from './dates'
import {
  diskText,
  failureText,
  holdsText,
  moreText,
  problemsOf,
  serviceText,
  type Disk,
  type Service,
  type SystemStatus,
} from './system'

const GB = 1024 * 1024 * 1024
const BEAT = '2026-12-31T13:02:00Z'
const ALL: Disk = {
  holds: ['database', 'documents', 'backups'],
  state: 'ok',
  free_bytes: 40 * GB,
  total_bytes: 80 * GB,
}
const RUNNING: Service[] = [
  { name: 'worker', state: 'running', last_seen_at: BEAT },
  { name: 'copias', state: 'running', last_seen_at: BEAT },
]

function aStatus(changes: Partial<SystemStatus> = {}): SystemStatus {
  return {
    version: '2026.12.31',
    database: { revision: '0015', up_to_date: true },
    disks: [ALL],
    services: RUNNING,
    ...changes,
  }
}

test('lo que guarda cada disco, en palabras', () => {
  expect(holdsText(ALL.holds)).toBe('La base de datos, los documentos y las copias')
  expect(holdsText(['database', 'documents'])).toBe('La base de datos y los documentos')
  expect(holdsText(['backups'])).toBe('Las copias')
  expect(holdsText(['tape'])).toBe('Tape')
})

test('AC-104: lo libre y el total, y si queda poco o está casi lleno, qué deja de funcionar', () => {
  expect(diskText(ALL)).toBe('40 GB libres de 80 GB')
  const documents: Disk = { ...ALL, holds: ['documents'], state: 'low', free_bytes: 4 * GB }
  expect(diskText(documents)).toBe('Queda poco: 4 GB libres de 80 GB')
  const full: Disk = { ...documents, state: 'full', free_bytes: 1.5 * GB }
  expect(diskText(full)).toBe(
    'Casi lleno: 1,5 GB libres de 80 GB. Ya no se pueden subir documentos.',
  )
  const backups: Disk = { ...full, holds: ['backups'] }
  expect(diskText(backups)).toBe(
    'Casi lleno: 1,5 GB libres de 80 GB. Puede que la siguiente copia no quepa.',
  )
})

test('AC-201: un disco que no se encuentra', () => {
  const missing: Disk = {
    holds: ['backups'],
    state: 'missing',
    free_bytes: null,
    total_bytes: null,
  }
  expect(diskText(missing)).toBe('No se encuentra')
})

test('AC-101, AC-102 y AC-201: cada servicio, en palabras', () => {
  const [worker, copias] = RUNNING as [Service, Service]
  expect(serviceText(worker)).toBe('En marcha')
  expect(serviceText({ ...worker, state: 'stopped' })).toBe(`Parado desde el ${dayAndTimeOf(BEAT)}`)
  expect(serviceText({ ...worker, state: 'never_seen', last_seen_at: null })).toBe(
    'No ha arrancado nunca',
  )
  expect(serviceText({ ...copias, state: 'unknown', last_seen_at: null })).toBe(
    'No se sabe: falta el disco de las copias',
  )
  expect(serviceText({ ...worker, state: 'dormido' })).toBe('dormido')
})

test.each([
  ['damaged', 'El fichero está dañado'],
  ['protected', 'El PDF tiene contraseña'],
  ['too_complex', 'Demasiado grande para prepararlo'],
  ['storage_full', 'No quedaba espacio'],
  ['interrupted', 'Se cortó a medias'],
  ['unexpected_error', 'Un error inesperado'],
  ['cosmic_ray', 'cosmic_ray'],
])('por qué falló un documento: %s', (reason, text) => {
  expect(failureText(reason)).toBe(text)
})

test('AC-001: si todo va bien, no hay nada que decir', () => {
  expect(problemsOf(aStatus(), '2026.12.31')).toEqual([])
})

test('AC-101 y AC-102: un servicio parado o que no ha arrancado nunca', () => {
  const services: Service[] = [
    { name: 'worker', state: 'stopped', last_seen_at: BEAT },
    { name: 'copias', state: 'never_seen', last_seen_at: null },
  ]
  expect(problemsOf(aStatus({ services }), '2026.12.31')).toEqual([
    `No se están preparando los documentos: el servicio está parado desde el ${dayAndTimeOf(BEAT)}.`,
    'No se están haciendo las copias de seguridad: el servicio no ha arrancado nunca.',
  ])
})

test('AC-104: poco espacio, y casi lleno', () => {
  const disks: Disk[] = [
    { ...ALL, holds: ['database', 'documents'], state: 'low', free_bytes: 4 * GB },
    { ...ALL, holds: ['backups'], state: 'full', free_bytes: 1.5 * GB },
  ]
  expect(problemsOf(aStatus({ disks }), '2026.12.31')).toEqual([
    'Queda poco espacio en el disco de la base de datos y los documentos: 4 GB libres.',
    'El disco de las copias está casi lleno. Puede que la siguiente copia no quepa.',
  ])
})

test('AC-105: la web y el servidor de versiones distintas', () => {
  expect(problemsOf(aStatus(), '2026.12.30')).toEqual([
    'La web y el servidor no son de la misma versión: hay que terminar la actualización.',
  ])
})

test('AC-201: sin el disco de las copias, tampoco se sabe si se hacen', () => {
  const disks: Disk[] = [
    { ...ALL, holds: ['database', 'documents'] },
    { holds: ['backups'], state: 'missing', free_bytes: null, total_bytes: null },
  ]
  const services: Service[] = [
    RUNNING[0] as Service,
    { name: 'copias', state: 'unknown', last_seen_at: null },
  ]
  expect(problemsOf(aStatus({ disks, services }), '2026.12.31')).toEqual([
    'No se encuentra el disco de las copias.',
    'No se sabe si se están haciendo las copias de seguridad: falta el disco de las copias.',
  ])
})

test('lo que no conoce la web sale tal cual, y también avisa', () => {
  const disks: Disk[] = [{ ...ALL, state: 'humid' }]
  const services: Service[] = [{ name: 'radio', state: 'dormido', last_seen_at: null }]
  expect(problemsOf(aStatus({ disks, services }), '2026.12.31')).toEqual([
    'El disco de la base de datos, los documentos y las copias: humid.',
    'radio: dormido.',
  ])
})

test('cuántas cosas más van mal', () => {
  expect(moreText(0)).toBe('')
  expect(moreText(1)).toBe('Y 1 cosa más.')
  expect(moreText(3)).toBe('Y 3 cosas más.')
})
