import { beforeEach, expect, test, vi } from 'vitest'

import { listenToZoom, type Point } from './gestures'

const box = document.createElement('div')
const target = { zoomBy: vi.fn(), toggleZoom: vi.fn(), fit: vi.fn() }
let listening = new AbortController()

beforeEach(() => {
  listening.abort()
  listening = new AbortController()
  vi.clearAllMocks()
  box.scrollBy = vi.fn()
  box.innerHTML = '<a href="#x">enlace</a><p>texto</p>'
  listenToZoom(box, target, listening.signal)
})

const at = (x: number, y: number): Point => ({ x, y })

/** jsdom no tiene pantalla táctil: solo lo que se mira de cada toque. */
function touch(type: string, points: readonly Point[], time = 0, on: Element = box) {
  const event = new Event(type, { bubbles: true, cancelable: true })
  const touches = points.map(({ x, y }) => ({ clientX: x, clientY: y }))
  Object.defineProperties(event, { touches: { value: touches }, timeStamp: { value: time } })
  on.dispatchEvent(event)
  return event
}

function tap(point: Point, time: number, on?: Element) {
  touch('touchstart', [point], time, on)
  return touch('touchend', [], time + 40, on)
}

test('dos dedos amplían lo que se han separado, donde están, y arrastran la página', () => {
  touch('touchstart', [at(100, 100), at(200, 100)])
  const moved = touch('touchmove', [at(90, 110), at(240, 110)])
  expect(moved.defaultPrevented).toBe(true)
  const [factor, around] = target.zoomBy.mock.calls[0]! as [number, Point]
  expect(factor).toBeCloseTo(1.5)
  expect(around).toMatchObject({ x: 165, y: 110 })
  expect(box.scrollBy).toHaveBeenCalledWith(-15, -10)
  // Cada movimiento cuenta desde el anterior.
  touch('touchmove', [at(90, 110), at(240, 110)])
  expect(target.zoomBy.mock.calls[1]![0]).toBe(1)
})

test('un dedo solo desplaza, y eso lo hace el navegador', () => {
  touch('touchstart', [at(100, 100)])
  expect(touch('touchmove', [at(100, 160)]).defaultPrevented).toBe(false)
  touch('touchend', [])
  expect(target.zoomBy).not.toHaveBeenCalled()
  expect(target.toggleZoom).not.toHaveBeenCalled()
})

test('un doble toque amplía ahí', () => {
  expect(tap(at(50, 60), 0).defaultPrevented).toBe(false)
  expect(tap(at(55, 62), 200).defaultPrevented).toBe(true)
  expect(target.toggleZoom.mock.calls[0]![0]).toMatchObject({ x: 55, y: 62 })
  // El tercero empieza otra vez.
  tap(at(55, 62), 300)
  expect(target.toggleZoom).toHaveBeenCalledTimes(1)
})

test('dos toques lentos, lejos uno de otro, en un enlace o con arrastre no son un doble toque', () => {
  tap(at(50, 60), 0)
  tap(at(50, 60), 400)
  tap(at(150, 60), 500)
  const link = box.querySelector('a')!
  tap(at(20, 20), 2000, link)
  expect(tap(at(20, 20), 2100, link).defaultPrevented).toBe(false)
  tap(at(50, 60), 4000)
  touch('touchstart', [at(50, 60)], 4100)
  touch('touchmove', [at(50, 120)], 4150)
  touch('touchend', [], 4200)
  expect(target.toggleZoom).not.toHaveBeenCalled()
})

test('la rueda amplía solo con Ctrl, y nunca de golpe', () => {
  const wheel = (deltaY: number, ctrlKey: boolean) => {
    const event = new WheelEvent('wheel', {
      deltaY,
      ctrlKey,
      clientX: 5,
      clientY: 6,
      cancelable: true,
    })
    box.dispatchEvent(event)
    return event.defaultPrevented
  }
  expect(wheel(-10, false)).toBe(false)
  expect(target.zoomBy).not.toHaveBeenCalled()
  expect(wheel(-10, true)).toBe(true)
  wheel(-1000, true)
  wheel(1000, true)
  const factors = target.zoomBy.mock.calls.map(([factor]) => factor as number)
  expect(factors[0]).toBeCloseTo(1.105, 2)
  expect(factors.slice(1)).toEqual([2, 0.5])
  expect(target.zoomBy.mock.calls[0]![1]).toEqual({ x: 5, y: 6 })
})

test('con el teclado, + y - amplían y 0 lo deja como al principio', () => {
  const press = (key: string, more = {}) =>
    box.dispatchEvent(new KeyboardEvent('keydown', { key, ...more }))
  press('+')
  press('-')
  expect(target.zoomBy.mock.calls).toEqual([[1.25], [0.8]])
  press('0')
  expect(target.fit).toHaveBeenCalledTimes(1)
  // Eso es el zoom del navegador.
  press('+', { ctrlKey: true })
  press('0', { metaKey: true })
  expect(target.zoomBy).toHaveBeenCalledTimes(2)
  expect(target.fit).toHaveBeenCalledTimes(1)
})

test('al cerrarse deja de escuchar', () => {
  listening.abort()
  tap(at(1, 1), 0)
  tap(at(1, 1), 100)
  box.dispatchEvent(new KeyboardEvent('keydown', { key: '+' }))
  expect(target.toggleZoom).not.toHaveBeenCalled()
  expect(target.zoomBy).not.toHaveBeenCalled()
})
