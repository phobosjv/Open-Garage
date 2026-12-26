import { randomUUID } from 'node:crypto'

import type { APIRequestContext, Page } from '@playwright/test'

import { addDocument } from './documents'
import {
  addColleague,
  addVehicle,
  expect,
  expectAccessible,
  expectNoSideScroll,
  signIn,
  succeed,
  test,
  type Account,
} from './support'

const button = (page: Page, name: string | RegExp) =>
  page.getByRole('button', { name, exact: true })
const link = (page: Page, name: string | RegExp) => page.getByRole('link', { name })
const title = (page: Page, name: string) => page.getByRole('heading', { name, level: 1 })
const dialog = (page: Page) => page.getByRole('dialog')
const answer = (page: Page, name: string) =>
  dialog(page).getByRole('button', { name, exact: true }).click()

async function open(page: Page, account: Omit<Account, 'workshop'>, path: string) {
  await page.goto(path)
  await signIn(page, { ...account, workshop: '' })
}

interface Customer {
  id: string
}

async function addCustomer(
  own: APIRequestContext,
  name: string,
  data: Record<string, unknown> = {},
): Promise<Customer> {
  const body = { data: { name, ...data } }
  return (await succeed(own.post('/api/v1/customers', body))).json()
}

async function archive(own: APIRequestContext, id: string) {
  await succeed(own.patch(`/api/v1/vehicles/${id}`, { data: { is_archived: true } }))
}

const vehicleOf = async (own: APIRequestContext, id: string) =>
  (await succeed(own.get(`/api/v1/vehicles/${id}`))).json()

/** Todos los textos caben en su sitio, también con la letra al doble. */
async function expectToFit(page: Page) {
  for (const size of ['200%', '100%']) {
    await page.evaluate((value) => (document.documentElement.style.fontSize = value), size)
    await expectNoSideScroll(page)
    const cut = await page.evaluate(() =>
      [...document.querySelectorAll('main span, main p, main li, dialog[open] p, dialog[open] li')]
        .filter((one) => one.clientWidth > 0 && one.scrollWidth > one.clientWidth + 1)
        .map((one) => one.className || one.outerHTML.slice(0, 80)),
    )
    expect(cut, `textos cortados con la letra al ${size}`).toEqual([])
  }
}

test('AC-028: al corregir un coche se crea su cliente, y cada ficha lleva a la otra', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addVehicle(own, 'La Vespa')
  await open(page, account, `/coches/${id}`)
  await button(page, 'Más opciones').click()
  await link(page, 'Corregir datos').click()
  await button(page, /^Cliente/).click()
  await expect(dialog(page)).toContainText('Aún no hay ningún cliente.')
  await answer(page, 'No está: crear cliente')
  await page.getByLabel('Nombre o alias').fill('Marta, la de la Vespa')
  await page.getByLabel('Teléfono').fill('600 000 000')
  await expectAccessible(page)
  await answer(page, 'Crear cliente')
  await expect(dialog(page)).toHaveCount(0)
  await expect(button(page, /^Cliente/)).toHaveText('Marta, la de la Vespa')
  await expect(button(page, /^Cliente/)).toBeFocused()
  await button(page, 'Guardar').click()

  await expect(page.getByRole('heading', { name: 'De quién es' })).toBeVisible()
  const call = link(page, 'Llamar a Marta, la de la Vespa')
  await expect(call).toHaveAttribute('href', 'tel:600000000')
  await expectAccessible(page)
  await link(page, /^Marta/).click()
  await expect(title(page, 'Marta, la de la Vespa')).toBeVisible()
  await expect(page).toHaveTitle('Cliente - Open Garage')
  await link(page, /^La Vespa/).click()
  await expect(page).toHaveURL(`/coches/${id}`)
})

test('se añade uno, se le pone a un coche nuevo, y luego se le quita', async ({
  page,
  account,
  own,
}) => {
  await open(page, account, '/')
  await button(page, 'Menú').click()
  await link(page, 'Tus clientes').click()
  await expect(page.getByText('Aún no hay ningún cliente.')).toBeVisible()
  await expectAccessible(page)
  await link(page, 'Añadir cliente').click()
  await page.getByLabel('Nombre o alias').fill('Paco, el del bar')
  await expectAccessible(page)
  await button(page, 'Guardar').click()
  await expect(title(page, 'Paco, el del bar')).toBeVisible()
  await expect(link(page, /^Llamar/)).toHaveCount(0)
  await button(page, 'Volver').click()
  await expect(page).toHaveURL('/clientes')

  const { id } = await addVehicle(own, 'El 205')
  await page.goto(`/coches/${id}/editar`)
  await button(page, /^Cliente/).click()
  await answer(page, 'Paco, el del bar')
  await button(page, 'Guardar').click()
  await expect(link(page, 'Paco, el del bar')).toBeVisible()
  await page.goto(`/coches/${id}/editar`)
  await button(page, /^Cliente/).click()
  await expectAccessible(page)
  await answer(page, 'Quitar el cliente')
  await expect(button(page, /^Cliente/)).toHaveText('Elige de quién es')
  await button(page, 'Guardar').click()
  await expect(title(page, 'El 205')).toBeVisible()
  await expect(page.getByText('De quién es')).toHaveCount(0)
  expect((await vehicleOf(own, id)).customer_id).toBeNull()
})

test('AC-029: corregirlo, y borrarlo viendo qué coches se quedan sin él', async ({
  page,
  account,
  own,
}) => {
  const { id: customer_id } = await addCustomer(own, 'Marta', { phone: '600000000' })
  const active = await addVehicle(own, 'La Vespa', { customer_id, plate: '0000 BBB' })
  const old = await addVehicle(own, 'El 205', { customer_id })
  await archive(own, old.id)

  await open(page, account, '/clientes')
  await link(page, /^Marta/).click()
  await link(page, 'Corregir datos').click()
  await page.getByLabel('Teléfono').fill('611 111 111')
  await page.getByLabel('Notas').fill('Llamar\npor la tarde')
  await button(page, 'Guardar').click()
  await expect(page.getByText('611 111 111')).toBeVisible()
  await expect(page.getByText('por la tarde')).toBeVisible()
  await expect(page.locator('main li')).toHaveText([/^La Vespa/, /^El 205.*archivado$/])
  await expectAccessible(page)

  await button(page, 'Borrar cliente').click()
  await expect(dialog(page)).toContainText('Conservan la matrícula, el alias y las notas')
  await expect(dialog(page).getByRole('listitem')).toHaveText(['La Vespa', 'El 205, archivado'])
  await expectAccessible(page)
  await answer(page, 'Borrar')
  await expect(page).toHaveURL('/clientes')
  await expect(page.getByText('Aún no hay ningún cliente.')).toBeVisible()
  for (const { id } of [active, old]) expect((await vehicleOf(own, id)).customer_id).toBeNull()
  expect((await vehicleOf(own, active.id)).plate).toBe('0000BBB')
  await page.goto(`/coches/${active.id}`)
  await expect(title(page, 'La Vespa')).toBeVisible()
  await expect(page.getByText('De quién es')).toHaveCount(0)
})

test('AC-030: eliminar un coche archivado envía a la papelera lo que solo era suyo', async ({
  page,
  account,
  own,
}) => {
  const { id, model } = await addVehicle(own, 'El 205')
  await addDocument(own, { title: 'Factura del embrague', vehicles: [id] })
  await addDocument(own, { title: 'Manual del 205', vehicles: [id], models: [model.id] })
  await open(page, account, `/coches/${id}`)
  await button(page, 'Más opciones').click()
  await answer(page, 'Archivar')
  await button(page, 'Eliminar para siempre').click()
  await expect(dialog(page)).toContainText(
    'Se pierden los datos de «El 205». No se puede deshacer.',
  )
  await expect(dialog(page)).toContainText('van a la papelera')
  await expectAccessible(page)
  await answer(page, 'Eliminar para siempre')
  await expect(title(page, 'El 205')).toHaveCount(0)
  expect((await own.get(`/api/v1/vehicles/${id}`)).status()).toBe(404)

  await page.goto('/papelera')
  await expect(link(page, 'Factura del embrague')).toBeVisible()
  await expect(link(page, 'Manual del 205')).toHaveCount(0)
})

test('AC-122: una cuenta corriente no borra clientes ni elimina coches', async ({
  page,
  own,
  playwright,
  baseURL,
}) => {
  const { id } = await addCustomer(own, 'Marta')
  const car = await addVehicle(own, 'El 205', { customer_id: id })
  await archive(own, car.id)
  await open(page, await addColleague(own, playwright, baseURL), `/clientes/${id}`)
  await expect(link(page, /^El 205/)).toBeVisible()
  await expect(link(page, 'Corregir datos')).toBeVisible()
  await expect(button(page, 'Borrar cliente')).toHaveCount(0)
  await link(page, /^El 205/).click()
  await expect(button(page, 'Recuperar')).toBeVisible()
  await expect(button(page, 'Eliminar para siempre')).toHaveCount(0)
})

test('AC-128: si lo borran mientras se corrige, lo dice y lo escrito sigue ahí', async ({
  page,
  account,
  own,
}) => {
  const { id } = await addCustomer(own, 'Marta')
  await open(page, account, `/clientes/${id}/editar`)
  await page.getByLabel('Notas').fill('Una nota larga')
  await succeed(own.delete(`/api/v1/customers/${id}`))
  await button(page, 'Guardar').click()
  await expect(page.getByRole('alert')).toHaveText('No se encontró el cliente')
  await expect(page.getByLabel('Notas')).toHaveValue('Una nota larga')
})

test('AC-208: uno inventado y uno de otro taller se ven igual', async ({
  page,
  account,
  neighbour,
}) => {
  const { id } = await addCustomer(neighbour, 'De otro taller')
  await open(page, account, '/clientes')
  await expect(page.getByText('Aún no hay ningún cliente.')).toBeVisible()
  for (const strange of [id, randomUUID()]) {
    for (const path of [`/clientes/${strange}`, `/clientes/${strange}/editar`]) {
      await page.goto(path)
      await expect(page.getByRole('alert')).toContainText('No se encontró el cliente')
      await expect(page.getByText('De otro taller')).toHaveCount(0)
    }
  }
})

test('AC-101 y AC-104: muchos clientes, y nombres largos en un móvil pequeño', async ({
  page,
  account,
  own,
}) => {
  const long = 'M'.repeat(80)
  const { id: customer_id } = await addCustomer(own, long, { phone: '+34600000000' })
  await addVehicle(own, 'W'.repeat(60), { customer_id })
  for (let number = 10; number < 35; number++) await addCustomer(own, `Cliente ${number}`)
  await page.setViewportSize({ width: 320, height: 640 })
  await open(page, account, '/clientes')
  await expect(page.locator('main li')).toHaveCount(24)
  await button(page, 'Ver más').click()
  await expect(page.locator('main li')).toHaveCount(26)
  await expect(page.locator('main li').nth(24)).toBeFocused()
  await expect(page.locator('main li').nth(24)).toHaveText('Cliente 34')
  await expectToFit(page)

  await link(page, long).first().click()
  await expect(link(page, /^W/)).toBeVisible()
  await expectToFit(page)
  await button(page, 'Borrar cliente').click()
  await expectToFit(page)
  await answer(page, 'No borrarlo')
  await link(page, /^W/).click()
  await expect(link(page, long).first()).toBeVisible()
  await expectToFit(page)
  await button(page, 'Más opciones').click()
  await answer(page, 'Archivar')
  await button(page, 'Eliminar para siempre').click()
  await expectToFit(page)
})
