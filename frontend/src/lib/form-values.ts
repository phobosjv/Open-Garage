import { fieldError } from './api'

/** Un campo vacío es un dato que no se sabe. */
export function textOrNull(text: string): string | null {
  return text.trim() === '' ? null : text
}

/** Lo que se ve en el campo cuando el dato no se sabe. */
export function textOf(value: string | number | null): string {
  return value === null ? '' : String(value)
}

type TextNames<Draft> = {
  [Name in keyof Draft]: Draft[Name] extends string ? Name : never
}[keyof Draft] &
  string

export interface BoundField {
  name: string
  value: string
  onChange: (value: string) => void
}

/** Une un campo con su dato del borrador, que se llama igual: `<TextField {...bind('year')} />`. */
export function bindTo<Draft>(draft: Draft, onChange: (part: Partial<Draft>) => void) {
  return (name: TextNames<Draft>): BoundField => ({
    name,
    value: String(draft[name]),
    onChange: (value: string) => onChange({ [name]: value } as Partial<Draft>),
  })
}

/** El número escrito, o `null` si el campo está vacío. */
export function numberOrNull(name: string, text: string): number | null {
  // Solo se quita el punto de los miles: «2.0» no son 20, y la API no lo sabría.
  const digits = text.trim().replace(/[\s.](?=\d{3}(?!\d))/g, '')
  if (digits === '') return null
  if (!/^\d+$/.test(digits))
    throw fieldError(name, 'Escribe solo el número, sin decimales ni letras')
  return Number(digits)
}
