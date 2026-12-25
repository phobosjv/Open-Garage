import { BYTES_PER_MB } from '../../lib/documents'

const OFFICE = 'application/vnd.openxmlformats-officedocument'

/** Lo que ofrece el dispositivo para elegir. Con los tipos, y no solo los nombres, para los móviles. */
export const ADMITTED = [
  'application/pdf,image/jpeg,image/png,image/webp,text/plain',
  `${OFFICE}.wordprocessingml.document,${OFFICE}.spreadsheetml.sheet`,
  '.pdf,.jpg,.jpeg,.png,.webp,.txt,.docx,.xlsx',
].join(',')

const ADMITTED_NAMES = /\.(pdf|jpe?g|jfif|png|webp|txt|docx|xlsx)$/i
const ADMITTED_TYPES = ['application/pdf', 'image/jpeg', 'image/png', 'image/webp']
const EXTENSION = /\.[a-z0-9]{1,5}$/i
const MAX_TITLE = 150

const NOT_ADMITTED =
  'Solo se admiten PDF, fotos (JPG, PNG, WebP), texto (.txt), Word (.docx) y Excel (.xlsx)'

export function tooLargeText(maxMb: number): string {
  return `El documento supera el máximo de ${maxMb} MB`
}

/**
 * Por qué no se va a admitir, si ya se sabe antes de enviarlo (AC-206). Sin extensión no se sabe: el
 * servidor mira lo que lleva dentro.
 */
export function problemOf(file: File, maxMb: number): string | null {
  const isKnown = ADMITTED_NAMES.test(file.name) || ADMITTED_TYPES.includes(file.type)
  if (!isKnown && EXTENSION.test(file.name)) return NOT_ADMITTED
  return file.size > maxMb * BYTES_PER_MB ? tooLargeText(maxMb) : null
}

/** Lo que se propone al elegirlo. */
export function suggestionFor(file: File | null): { title: string; kind: string } {
  if (file === null) return { title: '', kind: '' }
  const isPhoto = file.type.startsWith('image/')
  const title = titleFrom(file.name)
  return { title: isPhoto && isFromCamera(title) ? '' : title, kind: isPhoto ? 'photo' : '' }
}

/** «frenos_ibiza_v2.pdf» es «Frenos ibiza v2». */
function titleFrom(name: string): string {
  const words = name
    // En un Mac, una tilde puede venir como un signo aparte.
    .normalize('NFC')
    .replace(EXTENSION, '')
    .replace(/[\s_-]+/g, ' ')
    .trim()
  return (words.charAt(0).toUpperCase() + words.slice(1)).slice(0, MAX_TITLE)
}

/** Lo que escriben las cámaras, WhatsApp y las capturas de pantalla junto a la fecha o un número. */
const CAMERA_WORDS =
  /\b(img|image|imagen|foto|photo|dsc[nf]?|pxl|mp|mvimg|p|sam|gopr|wa|whatsapp|screenshot|captura|de|pantalla|a|las?|at|[ap]m)\b/gi

/** «IMG 2041» no dice nada del documento. */
function isFromCamera(title: string): boolean {
  const rest = title.replace(/([a-z])(\d)/gi, '$1 $2').replace(/(\d)([a-z])/gi, '$1 $2')
  return !/\p{L}/u.test(rest.replace(CAMERA_WORDS, ''))
}

/**
 * Si sigue como cuando se eligió. Si ha cambiado o se ha borrado, unos navegadores fallan como si no
 * hubiera red, otros envían el formulario sin él y otros se quedan esperando para siempre.
 */
export async function isIntact(file: File): Promise<boolean> {
  const reader = file.stream().getReader()
  let size = 0
  try {
    for (;;) {
      const { done, value } = await reader.read()
      if (done) return size === file.size
      size += value.length
    }
  } catch {
    return false
  }
}
