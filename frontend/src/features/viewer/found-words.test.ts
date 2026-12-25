import { expect, test } from 'vitest'

import { findWords } from './found-words'

/** Lo que se marcaría en una página así. */
function found(html: string, ...words: string[]): string[] {
  const page = document.createElement('div')
  page.innerHTML = html
  return findWords(page, words).map(String)
}

test.each<[string, string, string[], string[]]>([
  [
    'sin mirar mayúsculas ni tildes',
    'Presión, PRESION y presión',
    ['presión'],
    ['Presión', 'PRESION', 'presión'],
  ],
  ['solo la palabra entera', 'par, parte, aparte', ['par'], ['par']],
  ['varias, en su orden', 'par de apriete de la culata', ['culata', 'par'], ['par', 'culata']],
  [
    'con signos en medio, como sea que estén',
    'aceite 5W-30 o 5W 30',
    ['5W-30'],
    ['5W-30', '5W 30'],
  ],
  ['letras que van unidas', 'el \ufb01ltro', ['filtro'], ['\ufb01ltro']],
  ['tildes escritas aparte', 'la presio\u0301n', ['presión'], ['presio\u0301n']],
  ['palabras partidas con un guion que no se ve', 'cu\u00adlata', ['culata'], ['cu\u00adlata']],
  ['signos que en una búsqueda significan algo', 'a.b (c+ x', ['c+', '.*', '('], ['c']],
])('encuentra %s', (_, html, words, expected) => {
  expect(found(html, ...words)).toEqual(expected)
})

test('una palabra repartida en varios trozos es una sola', () => {
  const html = '<span>el par de apr</span><span>iete</span><br><span>de la culata</span>'
  expect(found(html, 'apriete')).toEqual(['apriete'])
})

test('la última de una línea y la primera de la siguiente son dos', () => {
  expect(found('<span>par</span><br><span>te</span>', 'parte')).toEqual([])
  expect(found('<span>par</span><br><span>te</span>', 'par')).toEqual(['par'])
})

test('sin palabras, o sin texto, no marca nada', () => {
  expect(found('par de apriete')).toEqual([])
  expect(found('par de apriete', '', '--')).toEqual([])
  expect(found('', 'par')).toEqual([])
})

test('no cambia la página', () => {
  const page = document.createElement('div')
  page.innerHTML = '<span>El par</span>'
  findWords(page, ['par'])
  expect(page.innerHTML).toBe('<span>El par</span>')
})
