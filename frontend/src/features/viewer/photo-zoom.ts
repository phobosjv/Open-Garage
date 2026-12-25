import type { Point, Zoomable } from './gestures'

const MAX_ZOOM = 8
const DOUBLE_TAP_ZOOM = 2.5

/** Una foto dentro de una caja que se desplaza. Al empezar se ve entera. */
export class PhotoZoom implements Zoomable {
  private zoom = 1

  constructor(
    private readonly box: HTMLElement,
    private readonly photo: HTMLImageElement,
    signal: AbortSignal,
  ) {
    // También avisa al empezar.
    const resized = new ResizeObserver(() => this.draw())
    resized.observe(box)
    signal.addEventListener('abort', () => resized.disconnect())
  }

  zoomBy(factor: number, around = this.center()) {
    const before = this.zoom
    this.zoom = Math.min(Math.max(before * factor, 1), MAX_ZOOM)
    const { box, photo } = this
    const { left, top } = box.getBoundingClientRect()
    const [x, y] = [around.x - left, around.y - top]
    const place = {
      x: box.scrollLeft + x - photo.offsetLeft,
      y: box.scrollTop + y - photo.offsetTop,
    }
    this.draw()
    const grown = this.zoom / before
    box.scrollLeft = place.x * grown + photo.offsetLeft - x
    box.scrollTop = place.y * grown + photo.offsetTop - y
  }

  toggleZoom(around: Point) {
    if (this.zoom > 1) this.fit()
    else this.zoomBy(DOUBLE_TAP_ZOOM, around)
  }

  fit() {
    this.zoom = 1
    this.draw()
  }

  private draw() {
    // Contando lo que ocupan las barras de desplazamiento: si no, al aparecer cambiarían el tamaño.
    const { offsetWidth, offsetHeight } = this.box
    const { naturalWidth, naturalHeight, style } = this.photo
    // Una foto pequeña no se amplía sola: saldría borrosa.
    const whole = Math.min(offsetWidth / naturalWidth, offsetHeight / naturalHeight, 1)
    // Hacia abajo: con decimales, al redondear el alto asoma una centésima de píxel.
    style.width = `${Math.floor(naturalWidth * whole) * this.zoom}px`
  }

  private center(): Point {
    const { left, top, width, height } = this.box.getBoundingClientRect()
    return { x: left + width / 2, y: top + height / 2 }
  }
}
