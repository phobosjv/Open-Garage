import { screen, waitFor } from '@testing-library/react'
import { expect, test } from 'vitest'

import { aPage, aSession, aVehicle, fakeApi, ok } from '../test/fake-api'
import { renderApp } from '../test/render-app'

test('al llegar por la dirección, «Volver» va subiendo hasta el inicio', async () => {
  fakeApi({
    'GET /sessions/current': ok(aSession()),
    'GET /vehicles/coche-1': ok(aVehicle()),
    'GET /vehicles?archived=false&limit=24&offset=0': aPage([aVehicle()]),
  })
  const { user, path } = renderApp('/coches/coche-1')
  await screen.findByRole('heading', { name: 'Ibiza rojo' })
  await user.click(screen.getByRole('button', { name: 'Volver' }))
  await screen.findByRole('heading', { name: 'Tus coches' })
  await user.click(screen.getByRole('button', { name: 'Volver' }))
  await waitFor(() => expect(path()).toBe('/'))
})
