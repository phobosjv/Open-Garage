import { beforeEach, expect, test, vi } from 'vitest'

import { logoPngOf, UNREADABLE_LOGO } from './logo-png'

// jsdom no abre ni dibuja imágenes. Que salga lo que tiene que salir se comprueba con Playwright.
const opener = vi.fn()
const drawImage = vi.fn()
const close = vi.fn()
let encoded: (type: string | undefined, size: string) => Blob | null

beforeEach(() => {
  opener.mockReset()
  drawImage.mockClear()
  close.mockClear()
  encoded = (type, size) => new Blob([size], { type })
  opener.mockImplementation(({ name }: File) => {
    const [width, height] = name.split(/[x.]/).map(Number)
    return width ? Promise.resolve({ width, height, close }) : Promise.reject(new Error('no'))
  })
  vi.stubGlobal('createImageBitmap', opener)
  const brush = { drawImage } as unknown as CanvasRenderingContext2D
  vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(brush as never)
  vi.spyOn(HTMLCanvasElement.prototype, 'toBlob').mockImplementation(function (
    this: HTMLCanvasElement,
    done,
    type,
  ) {
    done(encoded(type, `${this.width}x${this.height}`))
  })
})

/** El nombre dice lo que mide: `4000x3000.jpg`. */
const anImage = (name: string, type = 'image/jpeg') => new File(['x'], name, { type })

test.each([
  ['AC-011: una foto del móvil', '4000x3000.jpg', '512x384'],
  ['AC-109: un logo alargado', '1200x300.png', '512x128'],
  ['una foto en vertical', '3000x4000.webp', '384x512'],
  ['una línea', '2000x1.png', '512x1'],
  ['uno pequeño, que no se agranda', '300x100.png', '300x100'],
])('%s sale en PNG con su forma, de 512 px de lado como mucho', async (_, name, size) => {
  const logo = await logoPngOf(anImage(name))

  expect([logo.type, await logo.text()]).toEqual(['image/png', size])
  const [width, height] = size.split('x').map(Number)
  expect(drawImage.mock.lastCall?.slice(1)).toEqual([0, 0, width, height])
  expect(opener.mock.lastCall?.[1]).toEqual({ imageOrientation: 'from-image' })
  expect(close).toHaveBeenCalledOnce()
})

test.each([
  ['por su tipo', anImage('logo', 'image/svg+xml')],
  ['por su nombre', anImage('LOGO.SVG', '')],
])('AC-205: un SVG no se abre siquiera, %s', async (_, file) => {
  await expect(logoPngOf(file)).rejects.toMatchObject({ message: UNREADABLE_LOGO })
  expect(opener).not.toHaveBeenCalled()
})

test('AC-205: lo que el navegador no sabe abrir', async () => {
  await expect(logoPngOf(anImage('notas.txt', 'text/plain'))).rejects.toMatchObject({
    message: UNREADABLE_LOGO,
    fields: ['logo'],
  })
})

test('si no sale el PNG, lo dice, y la imagen abierta se cierra igual', async () => {
  encoded = () => null

  await expect(logoPngOf(anImage('800x600.png'))).rejects.toMatchObject({
    message: UNREADABLE_LOGO,
  })
  expect(close).toHaveBeenCalledOnce()
})
