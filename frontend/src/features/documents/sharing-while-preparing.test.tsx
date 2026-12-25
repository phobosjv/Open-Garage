import { act, screen } from '@testing-library/react'
import { afterEach, expect, test, vi } from 'vitest'

import {
  aCategory,
  aDocument,
  aPage,
  aPreparation,
  aSession,
  CATEGORIES,
  fakeApi,
  noContent,
  ok,
} from '../../test/fake-api'
import { renderApp } from '../../test/render-app'

const GET = 'GET /documents/documento-1'
const { account } = aSession()
const waiting = aDocument({ preparation: aPreparation({ state: 'pending' }) })

afterEach(() => void vi.useRealTimers())

/** Contesta cuando se le dice. */
function slow() {
  let answer: (response: Response) => void = () => undefined
  return {
    reply: () => new Promise<Response>((resolve) => (answer = resolve)),
    answer: (r: Response) => answer(r),
  }
}

test('si se comparte justo cuando llega cómo va, sigue diciendo que lo ven todos', async () => {
  vi.useFakeTimers({ shouldAdvanceTime: true })
  const [sharing, asking] = [slow(), slow()]
  const api = fakeApi({
    'GET /sessions/current': ok(aSession({ account: { ...account, role: 'owner' } })),
    [CATEGORIES]: aPage([aCategory()]),
    [GET]: ok(waiting),
    'PUT /documents/documento-1/sharing': sharing.reply,
  })
  const { user } = renderApp('/documentos/documento-1')
  await user.click(await screen.findByRole('button', { name: 'Más opciones' }))
  await user.click(screen.getByRole('button', { name: 'Compartir' }))
  api.reply(GET, asking.reply)
  await user.click(await screen.findByRole('button', { name: 'Compartir' }))
  await act(() => vi.advanceTimersByTimeAsync(5_000))
  expect(api.sent.filter(({ route }) => route === GET)).toHaveLength(2)
  await act(async () => {
    sharing.answer(noContent())
    asking.answer(ok(waiting))
    await new Promise((resolve) => setImmediate(resolve))
  })
  await screen.findByText('Ahora lo ven todos los talleres.')
  expect(screen.getByText('Quién lo ve').nextSibling?.textContent).toBe('Todos los talleres')
})
