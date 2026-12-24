import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { useParams } from 'react-router-dom'

import { Button } from '../../components/Button'
import { ErrorNotice } from '../../components/ErrorNotice'
import { FileButton } from '../../components/FileButton'
import { KeyTag } from '../../components/KeyTag'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import { UnsavedChanges } from '../../components/UnsavedChanges'
import { VehiclePhoto } from '../../components/VehicleCard'
import { centeredCrop, needsCrop, openPhoto, toCoverPhoto, type Crop } from '../../lib/cover-photo'
import { useGoBack } from '../../lib/navigation'
import { useLoad } from '../../lib/use-load'
import { useSending } from '../../lib/use-sending'
import { vehiclesApi, type Vehicle } from '../../lib/vehicles'
import styles from './photo.module.css'
import { PhotoFrame } from './PhotoFrame'

/** Cualquiera que el navegador sepa abrir. Si no sabe, lo dice al elegirla (AC-207). */
const ANY_PHOTO = 'image/*'

export function PhotoPage() {
  const { id = '' } = useParams()
  const { loaded } = useLoad(
    useCallback((signal: AbortSignal) => vehiclesApi.get(id, signal), [id]),
  )
  if (loaded.status === 'ready') return <PhotoSteps vehicle={loaded.data} />
  return (
    <Page title="Foto del coche" parent={`/coches/${id}`}>
      <Loaded from={loaded}>{() => null}</Loaded>
    </Page>
  )
}

/** La foto elegida, y lo último que se ha encuadrado de ella. */
interface Opened {
  /** Cada foto que se elige tiene el suyo, aunque sea la misma otra vez. */
  turn: number
  file: File
  bitmap: ImageBitmap
  crop: Crop
  isFromCamera: boolean
}

/** `cover` es lo que se va a guardar. Mientras no lo hay, se está encuadrando. */
function useCoverPhoto() {
  const [opened, setOpened] = useState<Opened | null>(null)
  const [cover, setCover] = useState<Blob | null>(null)
  const bitmap = opened?.bitmap
  // La de un móvil ocupa unos 50 MB abierta: no se espera a que el navegador haga limpieza.
  useEffect(() => () => bitmap?.close(), [bitmap])

  const pick = async (file: File, isFromCamera: boolean) => {
    const bitmap = await openPhoto(file)
    const { width, height } = bitmap
    const crop = centeredCrop(width, height)
    const ready = needsCrop(width, height) ? null : await toCoverPhoto(bitmap, crop)
    setOpened((last) => ({ turn: (last?.turn ?? 0) + 1, file, bitmap, crop, isFromCamera }))
    setCover(ready)
  }
  const cut = async (opened: Opened, crop: Crop) => {
    setCover(await toCoverPhoto(opened.bitmap, crop))
    setOpened({ ...opened, crop })
  }
  return { opened, cover, pick, cut, frameAgain: () => setCover(null) }
}

/** Guarda y vuelve a la pantalla de la que se vino. Desde entonces ya no hay nada que perder. */
function useSave(vehicleId: string) {
  const goBack = useGoBack(`/coches/${vehicleId}`)
  const isSaved = useRef(false)
  const save = async (cover: Blob) => {
    await vehiclesApi.putPhoto(vehicleId, cover)
    isSaved.current = true
    goBack()
  }
  return { isSaved, save }
}

type OnPick = (file: File, isFromCamera: boolean) => void

function PhotoSteps({ vehicle }: { vehicle: Vehicle }) {
  const { opened, cover, pick, cut, frameAgain } = useCoverPhoto()
  const { isSaved, save } = useSave(vehicle.id)
  const { isSending, error, send } = useSending()
  const onPick: OnPick = (file, isFromCamera) => void send(() => pick(file, isFromCamera))

  return (
    <Page title={titleOf(vehicle, opened, cover)} parent={`/coches/${vehicle.id}`}>
      {error && <ErrorNotice error={error} />}
      {!opened && <ChooseStep vehicle={vehicle} isOpening={isSending} onPick={onPick} />}
      {opened && !cover && (
        <FrameStep
          key={opened.turn}
          opened={opened}
          onCut={(crop) => void send(() => cut(opened, crop))}
          onPick={onPick}
        />
      )}
      {opened && cover && (
        <PreviewStep
          alias={vehicle.alias}
          cover={cover}
          isSending={isSending}
          onSave={() => void send(() => save(cover))}
        >
          <Button look="second" onClick={frameAgain}>
            Encuadrar
          </Button>
          <AnotherPhoto last={opened} onPick={onPick} />
        </PreviewStep>
      )}
      <UnsavedChanges hasChanges={() => opened !== null && !isSaved.current} />
    </Page>
  )
}

const FRAMING = 'Encuadra el coche'
const PREVIEW = 'Así queda'

function titleOf(vehicle: Vehicle, opened: Opened | null, cover: Blob | null): string {
  if (opened) return cover ? PREVIEW : FRAMING
  return vehicle.photo_url === null ? 'Poner foto' : 'Cambiar foto'
}

interface ChooseStepProps {
  vehicle: Vehicle
  isOpening: boolean
  onPick: OnPick
}

function ChooseStep({ vehicle, isOpening, onPick }: ChooseStepProps) {
  return (
    <>
      {vehicle.photo_url !== null && <VehiclePhoto url={vehicle.photo_url} />}
      <p>
        {vehicle.photo_url === null
          ? 'Ayuda a reconocer el coche de un vistazo. Solo la ve tu taller.'
          : 'Al guardar la nueva, esta se borra para siempre.'}
      </p>
      <FileButton accept={ANY_PHOTO} onPick={(file) => onPick(file, false)}>
        Elegir una foto
      </FileButton>
      <div className={styles.camera}>
        <FileButton look="second" accept={ANY_PHOTO} camera onPick={(file) => onPick(file, true)}>
          Hacer una foto
        </FileButton>
      </div>
      {isOpening && <p role="status">Abriendo la foto…</p>}
    </>
  )
}

/** Otra vez de donde salió esta: quien ha usado la cámara quiere repetir la foto. */
function AnotherPhoto({ last: { isFromCamera }, onPick }: { last: Opened; onPick: OnPick }) {
  return (
    <FileButton
      look="second"
      accept={ANY_PHOTO}
      camera={isFromCamera}
      onPick={(file) => onPick(file, isFromCamera)}
    >
      Otra foto
    </FileButton>
  )
}

interface FrameStepProps {
  opened: Opened
  onCut: (crop: Crop) => void
  onPick: OnPick
}

function FrameStep({ opened, onCut, onPick }: FrameStepProps) {
  const [crop, setCrop] = useState(opened.crop)
  const url = useObjectUrl(opened.file)
  return (
    <Step title={FRAMING}>
      <PhotoFrame url={url} photo={opened.bitmap} crop={crop} onChange={setCrop} />
      <div className={styles.pair}>
        <AnotherPhoto last={opened} onPick={onPick} />
        <Button onClick={() => onCut(crop)}>Recortar</Button>
      </div>
    </Step>
  )
}

interface PreviewStepProps {
  alias: string
  cover: Blob
  isSending: boolean
  onSave: () => void
  /** Lo que se puede hacer si no gusta. */
  children: ReactNode
}

/** Como se verá en la ficha y en las listas. */
function PreviewStep({ alias, cover, isSending, onSave, children }: PreviewStepProps) {
  const url = useObjectUrl(cover)
  return (
    <Step title={PREVIEW}>
      <div>
        <VehiclePhoto url={url} />
        <p className={styles.tag}>
          <KeyTag size="big">{alias}</KeyTag>
        </p>
      </div>
      <div className={styles.pair}>{children}</div>
      <Button disabled={isSending} onClick={onSave}>
        {isSending ? 'Guardando…' : 'Guardar'}
      </Button>
    </Step>
  )
}

/** El botón que se ha pulsado ya no está: el teclado va a lo nuevo, que se anuncia con su nombre. */
function Step({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section ref={focusOnMount} tabIndex={-1} aria-label={title} className={styles.step}>
      {children}
    </section>
  )
}

const focusOnMount = (element: HTMLElement | null) => {
  if (!element) return
  // Desde arriba, que es donde está la foto.
  element.focus({ preventScroll: true })
  window.scrollTo(0, 0)
}

/** Una dirección para enseñar algo que no ha salido del dispositivo. Vacía hasta que la hay. */
function useObjectUrl(content: Blob): string | null {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    const made = URL.createObjectURL(content)
    setUrl(made)
    return () => URL.revokeObjectURL(made)
  }, [content])
  return url
}
