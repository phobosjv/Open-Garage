import { cleanup, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { expect, test } from 'vitest'

import type { DocumentResponse, MatchResponse } from '../lib/api-types'
import type { FoundDocument } from '../lib/search'
import { aCategory, aFound, aPreparation } from '../test/fake-api'
import { DocumentList } from './DocumentList'
import { Growing } from './Growing'

const aMatch = (page: number | null, text: string): MatchResponse => ({
  source: page === null ? 'annotation' : 'page',
  page,
  fragments: [{ text, is_match: true }],
})

const listOf = (...found: FoundDocument[]) => (
  <MemoryRouter>
    <Growing page={{ items: found, total: 9 }} more={MORE}>
      <DocumentList found={found} categories={[aCategory()]} heading="h2" />
    </Growing>
  </MemoryRouter>
)
const MORE = { isLoading: false, error: null, load: () => Promise.resolve() }

function showList(document: Partial<DocumentResponse>, matches: MatchResponse[] = []) {
  const found = { ...aFound(document, { matches }), id: 'documento-1' }
  render(listOf(found))
  return screen
    .getAllByRole<HTMLAnchorElement>('link')
    .map((link) => [link.textContent, link.getAttribute('href'), link.target])
}

test('AC-012: el título lleva a la ficha, y cada página encontrada, a ella', () => {
  const links = showList({}, [aMatch(42, 'par'), aMatch(null, 'ojo')])
  expect(links).toEqual([
    ['Manual de tallerManual, en Motor', '/documentos/documento-1', ''],
    ['pág. 42par', '/documentos/documento-1/ver', ''],
  ])
  expect(screen.getByText('ojo').closest('a')).toBeNull()
})

test('las páginas de un Word se ven si ya tiene su versión en PDF', () => {
  const file = { format: 'docx' as const, size_bytes: 1000, original_name: 'x.docx' }
  const ready = { file, preparation: aPreparation({ has_pdf: true }) }
  expect(showList(ready, [aMatch(3, 'par')])[1]?.[1]).toBe('/documentos/documento-1/ver')
  cleanup()
  const waiting = { file, preparation: aPreparation({ has_pdf: false }) }
  expect(showList(waiting, [aMatch(3, 'par')])).toHaveLength(1)
})

test('AC-101: al traer más, el teclado va al documento entero, no a uno de sus enlaces', () => {
  const [one, other] = ['uno', 'otro'].map((id) => ({
    ...aFound({ id }, { matches: [aMatch(42, 'par')] }),
    id,
  }))
  const { rerender } = render(listOf(one!))
  rerender(listOf(one!, other!))
  expect(document.activeElement).toBe(screen.getAllByRole('listitem')[1])
})
