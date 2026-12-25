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
    if (length > shown.current && firstNew) targetIn(firstNew).focus()
    shown.current = length
  }, [length])
  return box
}

function targetIn(item: HTMLElement): HTMLElement {
  // Un documento lo pide para él entero: se lee el título y lo encontrado, no solo un enlace.
  if (item.hasAttribute('tabindex')) return item
  // El último enlace de un coche es el de su ficha: antes puede ir el de poner la foto.
  const target = item.querySelector<HTMLElement>('a:last-child, button')
  if (target) return target
  item.tabIndex = -1
  return item
}
