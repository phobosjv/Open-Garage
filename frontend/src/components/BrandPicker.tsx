import { useCallback, useState } from 'react'

import { useLoad } from '../lib/use-load'
import { loadBrands } from '../lib/vehicles'
import styles from './BrandPicker.module.css'
import { Dialog } from './Dialog'
import { TextField } from './Field'
import { Loaded } from './Loaded'

interface BrandPickerProps {
  onPick: (brand: string) => void
  onClose: () => void
}

/** Las marcas con algún modelo, para elegir una. Según se escribe, quedan las que encajan. */
export function BrandPicker({ onPick, onClose }: BrandPickerProps) {
  const [text, setText] = useState('')
  const { loaded } = useLoad(useCallback((signal: AbortSignal) => loadBrands(signal), []))
  return (
    <Dialog title="Elige la marca" onClose={onClose}>
      <TextField
        label="Marca"
        name="marca"
        type="search"
        value={text}
        onChange={setText}
        autoComplete="off"
        autoCorrect="off"
        data-first
      />
      <div className={styles.results}>
        <Loaded from={loaded}>
          {(brands) => <Brands brands={brands.filter(isLike(text))} onPick={onPick} />}
        </Loaded>
      </div>
    </Dialog>
  )
}

function Brands({
  brands,
  onPick,
}: {
  brands: readonly string[]
  onPick: (brand: string) => void
}) {
  if (brands.length === 0) return <p>No hay ninguna marca así.</p>
  return (
    <ul role="list" className={styles.brands}>
      {brands.map((brand) => (
        <li key={brand}>
          <button type="button" onClick={() => onPick(brand)}>
            {brand}
          </button>
        </li>
      ))}
    </ul>
  )
}

/** Sin contar mayúsculas, tildes, espacios ni signos, como las compara el servidor (VEH-R006). */
function isLike(text: string): (brand: string) => boolean {
  const wanted = comparable(text)
  return (brand) => comparable(brand).includes(wanted)
}

function comparable(text: string): string {
  return text
    .normalize('NFD')
    .toLowerCase()
    .replace(/[^a-z0-9+]/g, '')
}
