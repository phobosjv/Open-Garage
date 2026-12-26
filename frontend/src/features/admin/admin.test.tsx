import { screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import { anAdminSession, fakeApi, ok } from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

afterEach(() => void vi.unstubAllGlobals())

test('AC-009: el manual de administración se abre sin salir de la web', async () => {
  fakeApi({ 'GET /sessions/current': ok(anAdminSession()) })
  renderApp('/administracion')
  const name = /^Manual de administración/
  const link = await screen.findByRole<HTMLAnchorElement>('link', { name })
  expect(link.getAttribute('href')).toBe('/manual-de-administracion.pdf')
  expect(link.target).toBe('_blank')
})
