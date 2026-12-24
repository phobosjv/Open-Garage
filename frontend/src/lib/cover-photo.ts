import { fieldError } from './api'

/** Prepara en el propio dispositivo la foto de portada de un coche (VEH-R010). */

export interface Size {
  width: number
  height: number
}

/** Lo que se queda de una foto, en sus píxeles, ya girada. */
export interface Crop extends Size {
  x: number
  y: number
}

export interface Point {
  x: number
  y: number
}

/** Los dedos que hay sobre la foto: el punto medio y lo separados que están. */
export interface Grip extends Point {
  /** 0 si solo hay uno. */
  spread: number
}

export const MAX_ZOOM = 4
const MAX_WIDTH = 1200
/** El margen que admite el servidor. */
const TOLERANCE = 0.01
/** Con más, Firefox puede pasar del megabyte que admite el servidor. */
const QUALITY = 0.85
const CENTER: Point = { x: 0.5, y: 0.5 }
const UNREADABLE = 'Este navegador no puede abrir esa foto. Prueba con una JPG'

/** Si no es 4:3 en horizontal, con el 1 % de margen que admite el servidor. */
export function needsCrop(width: number, height: number): boolean {
  return Math.abs(width * 3 - height * 4) > height * 4 * TOLERANCE
}

/** El mayor recorte 4:3, centrado. */
export function centeredCrop(width: number, height: number): Crop {
  const unit = Math.min(width / 4, height / 3)
  const crop = { width: unit * 4, height: unit * 3 }
  return { x: (width - crop.width) / 2, y: (height - crop.height) / 2, ...crop }
}

/** Mueve el recorte, sin que se salga de la foto. */
export function moveCrop(photo: Size, crop: Crop, by: Point): Crop {
  return {
    ...crop,
    x: clamp(crop.x + by.x, 0, photo.width - crop.width),
    y: clamp(crop.y + by.y, 0, photo.height - crop.height),
  }
}

/** Cuánto se ha ampliado: 1 es el mayor recorte que cabe. */
export function zoomOf(photo: Size, crop: Crop): number {
  return centeredCrop(photo.width, photo.height).width / crop.width
}

/** Amplía o aleja. `around` es lo que no se mueve: de 0 a 1, desde la esquina del recorte. */
export function zoomCrop(photo: Size, crop: Crop, zoom: number, around = CENTER): Crop {
  const scale = clamp(zoom, 1, MAX_ZOOM)
  const { width, height } = centeredCrop(photo.width, photo.height)
  const zoomed = { ...crop, width: width / scale, height: height / scale }
  return moveCrop(photo, zoomed, {
    x: (crop.width - zoomed.width) * around.x,
    y: (crop.height - zoomed.height) * around.y,
  })
}

/** Los dedos han pasado de `before` a `after`, en la misma medida que `frame`: la foto va con ellos. */
export function dragCrop(photo: Size, crop: Crop, frame: Size, before: Grip, after: Grip): Crop {
  const isPinch = before.spread > 0 && after.spread > 0
  const zoom = zoomOf(photo, crop) * (isPinch ? after.spread / before.spread : 1)
  const around = { x: before.x / frame.width, y: before.y / frame.height }
  const zoomed = zoomCrop(photo, crop, zoom, around)
  const scale = zoomed.width / frame.width
  return moveCrop(photo, zoomed, {
    x: (before.x - after.x) * scale,
    y: (before.y - after.y) * scale,
  })
}

function clamp(value: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, value))
}

/** Abre la foto ya girada como indica ella misma. Si el navegador no sabe abrirla, lo dice. */
export async function openPhoto(file: Blob): Promise<ImageBitmap> {
  try {
    return await createImageBitmap(file, { imageOrientation: 'from-image' })
  } catch {
    throw fieldError('photo', UNREADABLE)
  }
}

/**
 * Un JPG de 1.200 × 900 como mucho. No amplía una más pequeña. Es una imagen dibujada de nuevo: no
 * lleva la ubicación ni ningún otro dato de la original.
 */
export async function toCoverPhoto(photo: ImageBitmap, crop: Crop): Promise<Blob> {
  const canvas = document.createElement('canvas')
  // En múltiplos de 4 la proporción sale exacta.
  canvas.width = Math.max(4, Math.floor(Math.min(MAX_WIDTH, crop.width) / 4) * 4)
  canvas.height = (canvas.width / 4) * 3
  const brush = canvas.getContext('2d')
  if (brush) {
    // Sin esto, lo transparente saldría negro: un JPG no lo admite.
    brush.fillStyle = '#fff'
    brush.fillRect(0, 0, canvas.width, canvas.height)
    brush.imageSmoothingQuality = 'high'
    const { x, y, width, height } = crop
    brush.drawImage(photo, x, y, width, height, 0, 0, canvas.width, canvas.height)
  }
  const cover = await new Promise<Blob | null>((resolve) =>
    canvas.toBlob(resolve, 'image/jpeg', QUALITY),
  )
  if (!brush || !cover) throw fieldError('photo', UNREADABLE)
  return cover
}
