/** «22 de diciembre de 2026». */
export function dayOf(moment: string): string {
  return new Date(moment).toLocaleDateString('es-ES', { dateStyle: 'long' })
}

/**
 * «3 de marzo de 2027», de un día sin hora (AAAA-MM-DD). Es el mismo en cualquier zona: pasarlo por
 * la del dispositivo lo movería al día anterior al oeste de Greenwich (AC-130).
 */
export function plainDayOf(day: string): string {
  return new Date(`${day}T00:00:00Z`).toLocaleDateString('es-ES', {
    dateStyle: 'long',
    timeZone: 'UTC',
  })
}

/** «2 de enero, a las 10:05», en la hora del dispositivo. */
export function dayAndTimeOf(moment: string): string {
  const date = new Date(moment)
  const day = date.toLocaleDateString('es-ES', { day: 'numeric', month: 'long' })
  const time = date.toLocaleTimeString('es-ES', { hour: '2-digit', minute: '2-digit' })
  return `${day}, a las ${time}`
}
