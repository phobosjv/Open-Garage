import type { APIRequestContext, Browser } from '@playwright/test'

import { addDocument, waitUntilRead } from '../e2e/documents'
import { addVehicle, findModel, succeed, type Account } from '../e2e/support'
import { drawCar, drawGuide } from './dibujos'

export const PASSWORD = 'una frase solo para el manual'

/** Con el nombre pedido, o con un número detrás si esa instalación ya lo tiene. */
export async function openWorkshop(admin: APIRequestContext, owner = 'Marta'): Promise<Account> {
  for (let turn = 1; ; turn += 1) {
    const mark = turn === 1 ? '' : ` ${turn}`
    const username = `${owner.toLowerCase()}${mark.trim()}`
    const workshop = `Taller de ${owner}${mark}`
    const data = { name: workshop, owner_username: username }
    const created = await admin.post('/api/v1/workshops', { data })
    if (created.status() === 409) continue
    const { temporary_password: password } = await (await succeed(Promise.resolve(created))).json()
    return { username, password, workshop }
  }
}

export async function choosePassword(own: APIRequestContext, { username, password }: Account) {
  await succeed(own.post('/api/v1/sessions', { data: { username, password } }))
  const change = { current_password: password, new_password: PASSWORD }
  await succeed(own.put('/api/v1/accounts/me/password', { data: change }))
}

/** Dos compañeras de Marta: Lola ya ha entrado, y Rosa aún tiene la contraseña temporal. */
export async function addColleagues(
  own: APIRequestContext,
  { username: marta }: Account,
  newDevice: () => Promise<APIRequestContext>,
) {
  const [lola, rosa] = ['lola', 'rosa'].map((name) => marta.replace('marta', name))
  await succeed(own.post('/api/v1/accounts', { data: { username: rosa } }))
  const created = await succeed(own.post('/api/v1/accounts', { data: { username: lola } }))
  const { temporary_password: password } = await created.json()
  const device = await newDevice()
  await choosePassword(device, { username: lola!, password, workshop: '' })
  await device.dispose()
}

const GENERAL: readonly (readonly [title: string, kind: string, category: string])[] = [
  ['Aceites y capacidades', 'datasheet', 'Aceites, líquidos y capacidades'],
  ['Cuadro de luces', 'diagram', 'Esquemas eléctricos'],
  ['Discos: medidas mínimas', 'datasheet', 'Discos y pastillas'],
  ['Purgado del circuito', 'guide', 'Circuito hidráulico'],
  ['Cambio de pastillas', 'guide', 'Discos y pastillas'],
]

/** Tres coches, uno sin foto, sus clientes y sus documentos. Devuelve lo que necesitan las capturas. */
export async function fillWorkshop(own: APIRequestContext, browser: Browser) {
  const golf = await findModel(own, 'volkswagen golf iii')
  await addVehicle(own, 'Golf gris', { model_id: golf.id })
  const paco = await addCustomer(own, 'Paco, el del bar', 'Mejor por la tarde.')
  await addCustomer(own, 'Olga')
  await addCustomer(own, 'Rosa, la de la Vespa')
  const kangoo = await findModel(own, 'renault kangoo i')
  const van = await addVehicle(own, 'Kangoo blanca', { model_id: kangoo.id, customer_id: paco })
  await addInspection(own, van.id)
  const ibiza = await findModel(own, 'seat ibiza ii')
  const data = { model_id: ibiza.id, customer_id: paco, plate: '0000 AAA', mileage_km: 187500 }
  const car = await addVehicle(own, 'Ibiza rojo', data)
  await putPhoto(own, van.id, await drawCar(browser, { color: '#f3f5f6', shape: 'van' }))
  await putPhoto(own, car.id, await drawCar(browser, { color: '#c0342b', shape: 'hatchback' }))

  for (const [title, kind, category] of GENERAL) await addDocument(own, { title, kind, category })
  const of = { models: [ibiza.id] }
  await addDocument(own, {
    title: 'Esquema de la bomba',
    kind: 'diagram',
    category: 'Motor',
    ...of,
  })
  const guide = await addDocument(own, {
    title: 'Cambio de la correa de distribución',
    kind: 'guide',
    category: 'Distribución',
    vehicles: [car.id],
    ...of,
    description: 'La que seguimos con el Ibiza en primavera.',
    file: await drawGuide(browser),
  })
  await waitUntilRead(own, guide.id)
  const note = { text: 'La tuerca del tensor estaba muy dura. Usar la llave larga.', page: 3 }
  await succeed(own.post(`/api/v1/documents/${guide.id}/annotations`, { data: note }))
  return { carId: car.id, customerId: paco, noPhotoAlias: 'Golf gris', guideId: guide.id }
}

/** La ITV de la Kangoo, que caduca dentro de 12 días: el inicio avisa de ella (DOC-R018). */
async function addInspection(own: APIRequestContext, vehicleId: string) {
  const category = 'Planes de mantenimiento'
  const data = { title: 'ITV de la Kangoo', kind: 'other', category, vehicles: [vehicleId] }
  const { id } = await addDocument(own, data)
  const expires = new Date(Date.now() + 12 * 24 * 60 * 60 * 1000)
  const issued = new Date(expires)
  issued.setFullYear(expires.getFullYear() - 1)
  // Las fechas van después: el ayudante de las pruebas e2e no las sube.
  const dates = { issued_on: dayOf(issued), expires_on: dayOf(expires) }
  await succeed(own.patch(`/api/v1/documents/${id}`, { data: dates }))
}

/** AAAA-MM-DD. Doce días de margen hacen que no importe en qué zona se calcula. */
const dayOf = (date: Date) => date.toISOString().slice(0, 10)

async function addCustomer(own: APIRequestContext, name: string, notes?: string): Promise<string> {
  const data = { name, notes, phone: '600 000 000' }
  return (await (await succeed(own.post('/api/v1/customers', { data }))).json()).id
}

async function putPhoto(own: APIRequestContext, id: string, { buffer, mimeType }: DrawnPhoto) {
  const headers = { 'Content-Type': mimeType }
  await succeed(own.put(`/api/v1/vehicles/${id}/photo`, { data: buffer, headers }))
}

type DrawnPhoto = Awaited<ReturnType<typeof drawCar>>
