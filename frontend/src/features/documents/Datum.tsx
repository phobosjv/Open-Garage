import type { ReactNode } from 'react'

/** Un dato con su nombre, dentro de un `dl`. */
export function Datum({ name, children }: { name: string; children: ReactNode }) {
  return (
    <div>
      <dt>{name}</dt>
      <dd>{children}</dd>
    </div>
  )
}
