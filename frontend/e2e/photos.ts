import type { Page } from '@playwright/test'

/**
 * Fotos inventadas. El rojo de cada punto dice a qué distancia está del lado izquierdo, y el verde, de
 * arriba: mirando un color se sabe de qué parte de la foto viene.
 */

interface PhotoOptions {
  width: number
  height: number
  type?: 'image/jpeg' | 'image/png' | 'image/webp'
  /** Como las de un móvil: guardada de lado, con la orden de girarla y con la ubicación. */
  fromPhone?: boolean
}

export interface PickedFile {
  name: string
  mimeType: string
  buffer: Buffer
}

export async function makePhoto(page: Page, options: PhotoOptions): Promise<PickedFile> {
  const { width, height, type = 'image/jpeg', fromPhone = false } = options
  const base64 = await page.evaluate(drawMap, { width, height, type })
  const drawn = Buffer.from(base64, 'base64')
  return {
    name: `IMG_2041.${type.slice(6)}`,
    mimeType: type,
    buffer: fromPhone
      ? Buffer.concat([drawn.subarray(0, 2), PHONE_DATA, drawn.subarray(2)])
      : drawn,
  }
}

async function drawMap({ width, height, type }: { width: number; height: number; type: string }) {
  const canvas = Object.assign(document.createElement('canvas'), { width, height })
  const brush = canvas.getContext('2d')!
  const across = brush.createLinearGradient(0, 0, width, 0)
  across.addColorStop(0, 'rgb(0 0 0)')
  across.addColorStop(1, 'rgb(255 0 0)')
  brush.fillStyle = across
  brush.fillRect(0, 0, width, height)
  const down = brush.createLinearGradient(0, 0, 0, height)
  down.addColorStop(0, 'rgb(0 0 0)')
  down.addColorStop(1, 'rgb(0 255 0)')
  brush.globalCompositeOperation = 'lighter'
  brush.fillStyle = down
  brush.fillRect(0, 0, width, height)
  return canvas.toDataURL(type, 0.95).split(',')[1]!
}

/** Los datos que añade un móvil (EXIF): «gírala un cuarto a la derecha» y una ubicación. */
const PHONE_DATA = (() => {
  const text = (value: string) => Buffer.from(value, 'latin1')
  const entry = (tag: number, type: number, count: number, value: Buffer) => {
    const head = Buffer.alloc(8)
    head.writeUInt16BE(tag, 0)
    head.writeUInt16BE(type, 2)
    head.writeUInt32BE(count, 4)
    return Buffer.concat([head, value])
  }
  const END = Buffer.alloc(4)
  const main = Buffer.concat([
    text('MM\0*\0\0\0\x08\0\x02'),
    entry(0x0112, 3, 1, text('\0\x06\0\0')),
    entry(0x8825, 4, 1, text('\0\0\0\x26')),
    END,
  ])
  const location = Buffer.concat([text('\0\x01'), entry(1, 2, 2, text('N\0\0\0')), END])
  const content = Buffer.concat([text('Exif\0\0'), main, location])
  const size = Buffer.alloc(2)
  size.writeUInt16BE(content.length + 2)
  return Buffer.concat([text('\xff\xe1'), size, content])
})()

export interface SeenPhoto {
  width: number
  height: number
  /** Rojo, verde y azul en cada punto pedido. */
  colors: number[][]
}

/** Abre una imagen y mira el color que tiene en unos puntos, que van de 0 a 1. */
export async function lookAt(
  page: Page,
  image: Buffer,
  points: readonly (readonly [number, number])[],
): Promise<SeenPhoto> {
  const base64 = image.toString('base64')
  return page.evaluate(
    async ({ base64, points }) => {
      const bytes = Uint8Array.from(atob(base64), (letter) => letter.charCodeAt(0))
      const photo = await createImageBitmap(new Blob([bytes]))
      const { width, height } = photo
      const canvas = Object.assign(document.createElement('canvas'), { width, height })
      const brush = canvas.getContext('2d')!
      brush.drawImage(photo, 0, 0)
      const colors = points.map(([x, y]) => {
        const at = [Math.floor(x * (width - 1)), Math.floor(y * (height - 1))] as const
        return [...brush.getImageData(...at, 1, 1).data].slice(0, 3)
      })
      return { width, height, colors }
    },
    { base64, points },
  )
}
