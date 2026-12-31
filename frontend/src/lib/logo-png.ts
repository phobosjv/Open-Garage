import { fieldError } from './api'

/** Lo más grande que guarda el servidor (IDN-R019). */
const MAX_SIDE = 512
export const UNREADABLE_LOGO =
  'No se ha podido abrir la imagen. Prueba con un PNG, un JPG o un WebP'
/** Un SVG es un documento que puede llevar código: no se admite (ADR-0026). */
const SVG_TYPE = 'image/svg+xml'
const SVG_NAME = /\.svg$/i

/** El logo elegido, reducido a 512 px de lado como mucho y en PNG. Falla si no se puede abrir. */
export async function logoPngOf(file: File): Promise<Blob> {
  if (file.type === SVG_TYPE || SVG_NAME.test(file.name)) throw unreadable()
  const image = await opened(file)
  try {
    return await redrawn(image)
  } finally {
    // La foto de un móvil ocupa unos 50 MB abierta: no se espera a que el navegador haga limpieza.
    image.close()
  }
}

/** Ya girada, como indica ella misma: así vienen las fotos del móvil. */
async function opened(file: File): Promise<ImageBitmap> {
  try {
    return await createImageBitmap(file, { imageOrientation: 'from-image' })
  } catch {
    throw unreadable()
  }
}

/**
 * Dibujada de nuevo, con su forma y sin agrandarla. Lo transparente sigue transparente, y no lleva
 * ningún dato de la original, como la ubicación de una foto.
 */
async function redrawn(image: ImageBitmap): Promise<Blob> {
  const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(image.width * scale))
  canvas.height = Math.max(1, Math.round(image.height * scale))
  const brush = canvas.getContext('2d')
  if (brush) {
    brush.imageSmoothingQuality = 'high'
    brush.drawImage(image, 0, 0, canvas.width, canvas.height)
  }
  const png = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'))
  if (!brush || !png) throw unreadable()
  return png
}

function unreadable() {
  return fieldError('logo', UNREADABLE_LOGO)
}
