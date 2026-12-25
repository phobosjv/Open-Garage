import { useEffect, useRef } from 'react'

/**
 * Para una lista con «Ver más»: al crecer, el teclado va a lo primero nuevo, porque el botón que tenía
 * puede haber desaparecido. Devuelve lo que se pone en la caja que contiene la lista.
 */
export function useGrowingList<Box extends HTMLElement = HTMLDivElement>(length: number) {
  const box = useRef<Box>(null)
  const shown = useRef(length)
  useEffect(() => {
    const firstNew = box.current?.querySelectorAll<HTMLElement>('li')[shown.current]
    if (length > shown.current && firstNew) {
      // El último enlace de un coche es el de su ficha: antes puede ir el de poner la foto.
      const target = firstNew.querySelector<HTMLElement>('a:last-child, button') ?? firstNew
      if (target === firstNew) firstNew.tabIndex = -1
      target.focus()
    }
    shown.current = length
  }, [length])
  return box
}
