import { fieldError } from '../../lib/api'

/** El número escrito, o `null` si el campo está vacío. */
export function numberOrNull(name: string, text: string): number | null {
  // Solo se quita el punto de los miles: «2.0» no son 20, y la API no lo sabría.
  const digits = text.trim().replace(/[\s.](?=\d{3}(?!\d))/g, '')
  if (digits === '') return null
  if (!/^\d+$/.test(digits))
    throw fieldError(name, 'Escribe solo el número, sin decimales ni letras')
  return Number(digits)
}
