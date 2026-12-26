import { fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { createMemoryRouter, Link, RouterProvider } from 'react-router-dom'
import { expect, test, vi } from 'vitest'

import { ApiError } from '../lib/api'
import { Button, ButtonLink } from './Button'
import { Dialog } from './Dialog'
import { ErrorNotice } from './ErrorNotice'
import { PasswordField, TextField } from './Field'
import { Form } from './Form'
import { Icon } from './Icon'
import { OptionButton, OptionFile, OptionLink, Options, OptionText } from './Options'
import { Page } from './Page'

const problem = (details = {}) =>
  new ApiError({ code: 'internal_error', message: 'Algo ha fallado', status: 500, details })

test('un fallo muestra su identificador, si lo hay', () => {
  const { rerender } = render(<ErrorNotice error={problem({ request_id: 'a1b2' })} />)
  expect(screen.getByRole('alert').textContent).toBe('Algo ha fallado a1b2')
  rerender(<ErrorNotice error={problem()} />)
  expect(screen.getByRole('alert').textContent).toBe('Algo ha fallado')
})

test('AC-304: lo que parece HTML se lee tal cual', () => {
  const text = '<img src=x onerror=alert(1)>'
  const error = new ApiError({ code: 'conflict', message: text, status: 409 })
  render(<ErrorNotice error={error} />)
  expect(screen.getByRole('alert').textContent).toBe(text)
  expect(document.querySelector('img')).toBeNull()
})

function OneField({ onSubmit }: { onSubmit: () => Promise<void> }) {
  const [alias, setAlias] = useState('')
  return (
    <Form fields={['alias']} onSubmit={onSubmit}>
      {(isSending) => (
        <>
          <TextField
            label="Alias"
            name="alias"
            hint="Como lo llamas"
            value={alias}
            onChange={setAlias}
          />
          <Button type="submit" disabled={isSending}>
            Guardar
          </Button>
        </>
      )}
    </Form>
  )
}

test('un formulario no se envía dos veces a la vez', async () => {
  let finish = () => {}
  const onSubmit = vi.fn(() => new Promise<void>((resolve) => (finish = resolve)))
  render(<OneField onSubmit={onSubmit} />)
  const form = document.querySelector('form')!
  fireEvent.submit(form)
  fireEvent.submit(form)
  expect(onSubmit).toHaveBeenCalledOnce()
  expect(screen.getByRole<HTMLButtonElement>('button').disabled).toBe(true)
  finish()
  await vi.waitFor(() => expect(screen.getByRole<HTMLButtonElement>('button').disabled).toBe(false))
})

test('al volver a enviar desaparece el fallo anterior', async () => {
  const onSubmit = vi.fn<() => Promise<void>>().mockRejectedValueOnce(problem()).mockResolvedValue()
  render(<OneField onSubmit={onSubmit} />)
  await userEvent.click(screen.getByRole('button'))
  await screen.findByRole('alert')
  await userEvent.click(screen.getByRole('button'))
  expect(screen.queryByRole('alert')).toBeNull()
})

test('la ayuda y el fallo de un campo se anuncian con él', async () => {
  const details = { fields: ['body.alias'] }
  const onSubmit = () =>
    Promise.reject(
      new ApiError({ code: 'validation_error', message: 'Falta', status: 422, details }),
    )
  render(<OneField onSubmit={onSubmit} />)
  const field = screen.getByLabelText('Alias')
  const notes = () => document.getElementById(field.getAttribute('aria-describedby')!)?.textContent
  expect(notes()).toBe('Como lo llamas')
  await userEvent.click(screen.getByRole('button'))
  expect(notes()).toBe('FaltaComo lo llamas')
})

test('la contraseña se puede ver', async () => {
  render(<PasswordField label="Contraseña" name="password" value="secreta" onChange={() => {}} />)
  const field = screen.getByLabelText('Contraseña')
  const eye = screen.getByRole('button', { name: 'Ver la contraseña' })
  expect(field.getAttribute('type')).toBe('password')
  await userEvent.click(eye)
  expect(field.getAttribute('type')).toBe('text')
  expect(eye.getAttribute('aria-pressed')).toBe('true')
})

test('una ventana se cierra con su botón, con Escape o pulsando fuera', () => {
  const onClose = vi.fn()
  render(
    <Dialog title="Menú" onClose={onClose}>
      <p>Dentro</p>
    </Dialog>,
  )
  const dialog = screen.getByRole('dialog', { name: 'Menú' })
  fireEvent.click(screen.getByText('Dentro'))
  expect(onClose).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
  fireEvent.click(dialog)
  fireEvent(dialog, new Event('cancel', { cancelable: true }))
  expect(onClose).toHaveBeenCalledTimes(3)
})

test('una ventana que hay que contestar no se cierra', () => {
  render(<Dialog title="Tu sesión ha terminado">Entra</Dialog>)
  const dialog = screen.getByRole<HTMLDialogElement>('dialog')
  const isAllowed = fireEvent(dialog, new Event('cancel', { cancelable: true }))
  expect(isAllowed).toBe(false)
  expect(screen.queryByRole('button', { name: 'Cerrar' })).toBeNull()
})

test('volver lleva a la pantalla anterior, o a la de arriba si se llegó por la dirección', async () => {
  const pages = [
    { path: '/buscar', element: <Link to="/coches/1">Abrir</Link> },
    { path: '/coches', element: <p>Todos los coches</p> },
    {
      path: '/coches/1',
      element: (
        <Page title="Ibiza rojo" tabTitle="Coche" parent="/coches">
          Ficha
        </Page>
      ),
    },
  ]
  const router = createMemoryRouter(pages, { initialEntries: ['/buscar'] })
  const { unmount } = render(<RouterProvider router={router} />)
  await userEvent.click(screen.getByRole('link', { name: 'Abrir' }))
  expect(document.title).toBe('Coche - Open Garage')
  await userEvent.click(screen.getByRole('button', { name: 'Volver' }))
  expect(router.state.location.pathname).toBe('/buscar')
  unmount()

  const direct = createMemoryRouter(pages, { initialEntries: ['/coches/1'] })
  render(<RouterProvider router={direct} />)
  await userEvent.click(screen.getByRole('button', { name: 'Volver' }))
  expect(direct.state.location.pathname).toBe('/coches')
})

test('cada opción de un menú es una fila, y se anuncia solo por su nombre', () => {
  const menu = (
    <Options>
      <OptionLink to="/coches">Tus coches</OptionLink>
      <OptionFile href="/manual-de-uso.pdf">Manual de uso</OptionFile>
      <OptionFile href="/documentos/1/file" isDownload>
        Descargar
      </OptionFile>
      <OptionText depth={1}>Sin página</OptionText>
    </Options>
  )
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: menu }])} />)
  expect(screen.getAllByRole('listitem')).toHaveLength(4)
  expect(screen.getByRole('link', { name: 'Tus coches' }).getAttribute('href')).toBe('/coches')
  const manual = screen.getByRole('link', { name: 'Manual de uso' })
  expect([manual.getAttribute('target'), manual.getAttribute('rel')]).toEqual([
    '_blank',
    'noopener',
  ])
  expect(screen.getByRole('link', { name: 'Descargar' }).hasAttribute('download')).toBe(true)
})

test('una opción que quita algo se pulsa como las demás, salvo si está desactivada', async () => {
  const onClick = vi.fn()
  const option = (disabled: boolean) => (
    <Options>
      <OptionButton isDangerous disabled={disabled} onClick={onClick}>
        Quitar foto
      </OptionButton>
    </Options>
  )
  const { rerender } = render(option(false))
  await userEvent.click(screen.getByRole('button', { name: 'Quitar foto' }))
  rerender(option(true))
  await userEvent.click(screen.getByRole('button', { name: 'Quitar foto' }))
  expect(onClick).toHaveBeenCalledTimes(1)
})

test('un atajo o una acción con dibujo se anuncian solo por su texto', () => {
  const card = (
    <>
      <ButtonLink look="shortcut" to="/coches/nuevo">
        <Icon name="plus" />
        Añadir coche
      </ButtonLink>
      <Button look="action">
        <Icon name="edit" />
        Corregir
      </Button>
    </>
  )
  render(<RouterProvider router={createMemoryRouter([{ path: '/', element: card }])} />)
  const shortcut = screen.getByRole('link', { name: 'Añadir coche' })
  expect(shortcut.getAttribute('href')).toBe('/coches/nuevo')
  expect(screen.getByRole('button', { name: 'Corregir' }).getAttribute('type')).toBe('button')
})
