import { useCallback, useEffect, useState } from 'react'

import { usePages } from '../lib/use-pages'
import { engineText, modelsApi, modelTitle, type VehicleModel } from '../lib/vehicles'
import { TextField } from './Field'
import { Growing } from './Growing'
import { Loaded } from './Loaded'
import styles from './ModelSearch.module.css'

const PAGE_SIZE = 20
const PAUSE_MS = 250

interface ModelSearchProps {
  text: string
  onChange: (text: string) => void
  onPick: (model: VehicleModel) => void
}

/** Buscar un modelo según se escribe, y elegirlo. */
export function ModelSearch({ text, onChange, onPick }: ModelSearchProps) {
  return (
    <>
      <TextField
        label="Marca, modelo o motor"
        name="q"
        type="search"
        value={text}
        onChange={onChange}
        autoComplete="off"
        autoCorrect="off"
        enterKeyHint="search"
        data-first
      />
      <Results text={text} onPick={onPick} />
    </>
  )
}

function Results({ text, onPick }: Pick<ModelSearchProps, 'text' | 'onPick'>) {
  const words = useSettled(text.trim())
  return (
    <div className={styles.results}>
      {words === '' ? (
        <p>Escribe algo, como «seat ibiza», y elige el tuyo.</p>
      ) : (
        <FoundModels words={words} onPick={onPick} />
      )}
    </div>
  )
}

/** El texto cuando se deja de escribir, para no preguntar con cada letra. */
function useSettled(text: string): string {
  const [settled, setSettled] = useState(text)
  useEffect(() => {
    const wait = setTimeout(() => setSettled(text), PAUSE_MS)
    return () => clearTimeout(wait)
  }, [text])
  return settled
}

interface FoundModelsProps extends Pick<ModelSearchProps, 'onPick'> {
  words: string
}

function FoundModels({ words, onPick }: FoundModelsProps) {
  const { loaded, more } = usePages(
    useCallback(
      (offset: number, signal?: AbortSignal) => modelsApi.find(words, PAGE_SIZE, offset, signal),
      [words],
    ),
  )
  return (
    <Loaded from={loaded}>
      {(page) => (
        <>
          <p role="status">{countText(page.total)}</p>
          <Growing page={page} more={more}>
            <ul role="list" className={styles.models}>
              {page.items.map((model) => (
                <li key={model.id}>
                  <button type="button" onClick={() => onPick(model)}>
                    <strong>{modelTitle(model)}</strong>
                    <span>{engineText(model)}</span>
                  </button>
                </li>
              ))}
            </ul>
          </Growing>
        </>
      )}
    </Loaded>
  )
}

function countText(total: number): string {
  if (total === 0) return 'Ningún modelo con esas palabras.'
  return total === 1 ? '1 modelo' : `${total} modelos`
}
