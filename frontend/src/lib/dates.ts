/** «22 de diciembre de 2026». */
export function dayOf(moment: string): string {
  return new Date(moment).toLocaleDateString('es-ES', { dateStyle: 'long' })
}
