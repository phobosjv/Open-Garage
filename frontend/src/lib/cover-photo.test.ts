import { expect, test, vi } from 'vitest'

import {
  centeredCrop,
  dragCrop,
  MAX_ZOOM,
  moveCrop,
  needsCrop,
  openPhoto,
  zoomCrop,
  zoomOf,
  type Crop,
} from './cover-photo'

const PORTRAIT = { width: 3000, height: 4000 }
const WIDEST = centeredCrop(3000, 4000)
const FRAME = { width: 300, height: 225 }

function expectInside({ x, y, width, height }: Crop, photo = PORTRAIT) {
  expect(x).toBeGreaterThanOrEqual(0)
  expect(y).toBeGreaterThanOrEqual(0)
  expect(x + width).toBeLessThanOrEqual(photo.width + 1e-6)
  expect(y + height).toBeLessThanOrEqual(photo.height + 1e-6)
  expect(width / height).toBeCloseTo(4 / 3)
}

test.each([
  [4000, 3000, false],
  [1010, 750, false], // un 1 % de más todavía vale
  [990, 750, false],
  [1015, 750, true],
  [985, 750, true],
  [3000, 4000, true],
  [4000, 2250, true],
  [1000, 1000, true],
])('una foto de %i × %i pide encuadrarla: %s', (width, height, expected) => {
  expect(needsCrop(width, height)).toBe(expected)
})

test.each([
  ['en vertical', 3000, 4000, { x: 0, y: 875, width: 3000, height: 2250 }],
  ['panorámica', 4000, 1500, { x: 1000, y: 0, width: 2000, height: 1500 }],
  ['ya 4:3', 4000, 3000, { x: 0, y: 0, width: 4000, height: 3000 }],
])('el recorte de partida es el mayor, centrado: %s', (_, width, height, crop) => {
  expect(centeredCrop(width, height)).toEqual(crop)
})

test('AC-009: al moverlo no se sale por ningún lado', () => {
  expect(moveCrop(PORTRAIT, WIDEST, { x: 50, y: -100 })).toEqual({ ...WIDEST, y: 775 })
  expect(moveCrop(PORTRAIT, WIDEST, { x: 0, y: -9999 }).y).toBe(0)
  expect(moveCrop(PORTRAIT, WIDEST, { x: 0, y: 9999 }).y).toBe(4000 - 2250)
})

test('ampliar deja quieto el centro, y no pasa de los límites', () => {
  const doubled = zoomCrop(PORTRAIT, WIDEST, 2)
  expect(doubled).toEqual({ x: 750, y: 1437.5, width: 1500, height: 1125 })
  expect(zoomOf(PORTRAIT, doubled)).toBe(2)
  expect(zoomOf(PORTRAIT, zoomCrop(PORTRAIT, WIDEST, 99))).toBe(MAX_ZOOM)
  expect(zoomCrop(PORTRAIT, doubled, 0.1)).toEqual(WIDEST)
})

test('AC-009: al alejar desde una esquina tampoco se sale', () => {
  const corner = moveCrop(PORTRAIT, zoomCrop(PORTRAIT, WIDEST, 4), { x: 9999, y: 9999 })
  for (const zoom of [3, 2, 1.2, 1]) expectInside(zoomCrop(PORTRAIT, corner, zoom))
})

test('con un dedo, la foto va con él', () => {
  const start = zoomCrop(PORTRAIT, WIDEST, 2) // cada punto del marco son 5 píxeles
  const moved = dragCrop(
    PORTRAIT,
    start,
    FRAME,
    { x: 100, y: 100, spread: 0 },
    { x: 120, y: 90, spread: 0 },
  )
  expect(moved).toEqual({ ...start, x: start.x - 100, y: start.y + 50 })
})

test('con dos dedos se amplía, y lo que hay entre ellos no se mueve', () => {
  const grip = { x: 60, y: 45, spread: 50 }
  const zoomed = dragCrop(PORTRAIT, WIDEST, FRAME, grip, { ...grip, spread: 100 })
  expect(zoomOf(PORTRAIT, zoomed)).toBeCloseTo(2)
  // Lo que estaba a un quinto del marco sigue a un quinto.
  expect(zoomed.x + zoomed.width / 5).toBeCloseTo(WIDEST.x + WIDEST.width / 5)
  expect(zoomed.y + zoomed.height / 5).toBeCloseTo(WIDEST.y + WIDEST.height / 5)
})

test('al poner o quitar el segundo dedo no da un salto', () => {
  const one = { x: 60, y: 45, spread: 0 }
  const same = dragCrop(PORTRAIT, WIDEST, FRAME, one, { ...one, spread: 80 })
  expect(same).toEqual(WIDEST)
})

test('AC-207: si el navegador no sabe abrirla, dice qué hacer', async () => {
  vi.stubGlobal('createImageBitmap', () => Promise.reject(new DOMException('no', 'EncodingError')))
  await expect(openPhoto(new Blob(['x']))).rejects.toMatchObject({
    code: 'validation_error',
    message: 'Este navegador no puede abrir esa foto. Prueba con una JPG',
  })
})
