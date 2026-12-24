import { useCallback, useEffect, useState } from 'react'

import { Button } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { ErrorNotice } from '../../components/ErrorNotice'
import { TextField } from '../../components/Field'
import { Loaded } from '../../components/Loaded'
import { usePages } from '../../lib/use-pages'
import { engineText, modelsApi, modelTitle, type VehicleModel } from '../../lib/vehicles'
import { EMPTY_MODEL } from './model-draft'
import { ModelForm } from './ModelForm'
import styles from './vehicles.module.css'

const PAGE_SIZE = 20
const PAUSE_MS = 250

interface ModelPickerProps {
  onPick: (model: VehicleModel) => void
  onClose: () => void
}

/** Elegir un modelo, o crearlo si no está, sin salir de lo que se estaba haciendo. */
export function ModelPicker({ onPick, onClose }: ModelPickerProps) {
  const [isCreating, setCreating] = useState(false)
  const [text, setText] = useState('')
  // Aquí, y no en el formulario: volver a buscar no borra lo escrito.
  const [draft, setDraft] = useState(EMPTY_MODEL)

  if (isCreating) {
    return (
      <Dialog key="create" title="Modelo nuevo" onClose={onClose} isSticky>
        <Button look="link" onClick={() => setCreating(false)}>
          Volver a buscar
        </Button>
        <ModelForm draft={draft} onChange={setDraft} onPick={onPick} />
      </Dialog>
    )
  }
  return (
    <Dialog key="search" title="Elige el modelo" onClose={onClose}>
      <TextField
        label="Marca, modelo o motor"
        name="q"
        type="search"
        value={text}
        onChange={setText}
        autoComplete="off"
        autoCorrect="off"
        enterKeyHint="search"
        data-first
      />
      <Results text={text} onPick={onPick} />
      <Button look="second" onClick={() => setCreating(true)}>
        No está: crear modelo
      </Button>
    </Dialog>
  )
}

function Results({ text, onPick }: { text: string; onPick: (model: VehicleModel) => void }) {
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

function FoundModels({ words, onPick }: { words: string; onPick: (model: VehicleModel) => void }) {
  const { loaded, more } = usePages(
    useCallback(
      (offset: number, signal?: AbortSignal) => modelsApi.find(words, PAGE_SIZE, offset, signal),
      [words],
    ),
  )
  return (
    <Loaded from={loaded}>
      {({ items, total }) => (
        <>
          <p role="status">{countText(total)}</p>
          <ul role="list" className={styles.models}>
            {items.map((model) => (
              <li key={model.id}>
                <button type="button" onClick={() => onPick(model)}>
                  <strong>{modelTitle(model)}</strong>
                  <span>{engineText(model)}</span>
                </button>
              </li>
            ))}
          </ul>
          {more.error && <ErrorNotice error={more.error} />}
          {items.length < total && (
            <Button look="second" disabled={more.isLoading} onClick={() => void more.load()}>
              Ver más
            </Button>
          )}
        </>
      )}
    </Loaded>
  )
}

function countText(total: number): string {
  if (total === 0) return 'Ningún modelo con esas palabras.'
  return total === 1 ? '1 modelo' : `${total} modelos`
}
