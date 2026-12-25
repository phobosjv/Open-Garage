export interface Point {
  x: number
  y: number
}

/** Lo que se puede ampliar: las páginas de un PDF o una foto. Los puntos son de la pantalla. */
export interface Zoomable {
  /** Lo que hay en ese punto no se mueve de sitio. Si no se dice, el centro. */
  zoomBy(factor: number, around?: Point): void
  /** Con un doble toque: amplía ahí, o vuelve al tamaño del principio. */
  toggleZoom(around: Point): void
  /** Al tamaño del principio. */
  fit(): void
}

/** Lo que amplía cada pulsación de un botón o de una tecla. */
export const ZOOM_STEP = 1.25

const DOUBLE_TAP_MS = 300
const TAP_REACH_PX = 24

/** Dos dedos, doble toque, la rueda del ratón con Ctrl y el teclado. */
export function listenToZoom(box: HTMLElement, target: Zoomable, signal: AbortSignal) {
  listenToFingers(box, target, signal)
  // Los paneles táctiles de los portátiles cuentan así el gesto de ampliar.
  const onWheel = (event: WheelEvent) => {
    if (!event.ctrlKey) return
    event.preventDefault()
    const factor = Math.exp(-event.deltaY / 100)
    target.zoomBy(Math.min(Math.max(factor, 0.5), 2), pointOf(event))
  }
  box.addEventListener('wheel', onWheel, { passive: false, signal })
  box.addEventListener('keydown', (event) => zoomWithKey(event, target), { signal })
}

function zoomWithKey(event: KeyboardEvent, target: Zoomable) {
  // Con Ctrl es el zoom del navegador, que amplía también las barras.
  if (event.ctrlKey || event.metaKey || event.altKey) return
  if (event.key === '+') target.zoomBy(ZOOM_STEP)
  else if (event.key === '-') target.zoomBy(1 / ZOOM_STEP)
  else if (event.key === '0') target.fit()
}

function listenToFingers(box: HTMLElement, target: Zoomable, signal: AbortSignal) {
  let grip: Grip | null = null
  let tap: Tap | null = null

  const onStart = ({ touches, timeStamp }: TouchEvent) => {
    grip = touches.length === 2 ? gripOf(touches) : null
    const point = pointOf(touches[0]!)
    const isSecond = isSecondTap(tap, point, timeStamp)
    tap = touches.length === 1 ? { ...point, time: timeStamp, isSecond } : null
  }
  const onMove = (event: TouchEvent) => {
    if (tap && !isNear(tap, pointOf(event.touches[0]!))) tap = null
    if (!grip || event.touches.length !== 2) return
    // Si el dedo ya estaba desplazando la página, el navegador no deja pararlo.
    if (event.cancelable) event.preventDefault()
    const next = gripOf(event.touches)
    box.scrollBy(grip.x - next.x, grip.y - next.y)
    target.zoomBy(next.spread / grip.spread, next)
    grip = next
  }
  const onEnd = (event: TouchEvent) => {
    grip = null
    if (!tap?.isSecond || isLink(event.target)) return
    event.preventDefault()
    target.toggleZoom(tap)
    tap = null
  }
  box.addEventListener('touchstart', onStart, { passive: true, signal })
  box.addEventListener('touchmove', onMove, { passive: false, signal })
  box.addEventListener('touchend', onEnd, { signal })
}

interface Grip extends Point {
  spread: number
}

interface Tap extends Point {
  time: number
  isSecond: boolean
}

function isSecondTap(tap: Tap | null, point: Point, time: number): boolean {
  return tap !== null && !tap.isSecond && time - tap.time < DOUBLE_TAP_MS && isNear(tap, point)
}

function isNear(one: Point, other: Point): boolean {
  return Math.hypot(one.x - other.x, one.y - other.y) < TAP_REACH_PX
}

function isLink(target: EventTarget | null): boolean {
  return target instanceof Element && target.closest('a[href]') !== null
}

const pointOf = ({ clientX, clientY }: { clientX: number; clientY: number }): Point => ({
  x: clientX,
  y: clientY,
})

function gripOf(touches: TouchList): Grip {
  const [one, other] = [pointOf(touches[0]!), pointOf(touches[1]!)]
  return {
    x: (one.x + other.x) / 2,
    y: (one.y + other.y) / 2,
    spread: Math.hypot(one.x - other.x, one.y - other.y),
  }
}
