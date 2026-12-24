import {
  useId,
  useRef,
  type CSSProperties,
  type Dispatch,
  type KeyboardEvent,
  type PointerEvent,
  type SetStateAction,
} from 'react'

import {
  dragCrop,
  MAX_ZOOM,
  moveCrop,
  zoomCrop,
  zoomOf,
  type Crop,
  type Grip,
  type Point,
  type Size,
} from '../../lib/cover-photo'
import styles from './photo.module.css'

/** Hacia dónde va el recorte. Al revés que la flecha, porque lo que se mueve es la foto. */
const ARROWS: Readonly<Record<string, Point>> = {
  ArrowLeft: { x: 1, y: 0 },
  ArrowRight: { x: -1, y: 0 },
  ArrowUp: { x: 0, y: 1 },
  ArrowDown: { x: 0, y: -1 },
}
/** Lo que avanza con cada pulsación, en partes del marco. */
const ARROW_STEP = 0.02

interface PhotoFrameProps {
  /** `null` mientras se prepara. */
  url: string | null
  photo: Size
  crop: Crop
  onChange: Dispatch<SetStateAction<Crop>>
}

/** La foto se mueve y se amplía detrás de un marco fijo de 4:3 (AC-009). */
export function PhotoFrame({ url, photo, crop, onChange }: PhotoFrameProps) {
  const hintId = useId()
  const { frame, handlers } = useFingers((size, before, after) =>
    onChange((crop) => dragCrop(photo, crop, size, before, after)),
  )
  const moveWithArrows = (event: KeyboardEvent) => {
    const arrow = ARROWS[event.key]
    if (!arrow) return
    event.preventDefault()
    const step = crop.width * ARROW_STEP
    onChange((crop) => moveCrop(photo, crop, { x: arrow.x * step, y: arrow.y * step }))
  }

  return (
    <>
      <div
        className={styles.stage}
        // Sin esto, un lector de pantalla se queda las flechas para él.
        role="application"
        aria-label="Encuadre de la foto"
        aria-describedby={hintId}
        tabIndex={0}
        onKeyDown={moveWithArrows}
        {...handlers}
      >
        <div ref={frame} className={styles.frame}>
          {url !== null && <img src={url} alt="" style={placeOf(photo, crop)} />}
        </div>
      </div>
      <p id={hintId} className={styles.hint}>
        Mueve la foto con el dedo, con el ratón o con las flechas del teclado.
      </p>
      <Zoom
        value={zoomOf(photo, crop)}
        onChange={(zoom) => onChange((crop) => zoomCrop(photo, crop, zoom))}
      />
    </>
  )
}

function Zoom({ value, onChange }: { value: number; onChange: (zoom: number) => void }) {
  return (
    <label className={styles.zoom}>
      Ampliar
      <input
        type="range"
        min={1}
        max={MAX_ZOOM}
        step={0.05}
        value={value}
        onChange={({ target }) => onChange(target.valueAsNumber)}
      />
    </label>
  )
}

/** En partes del marco: así da igual lo que mida en cada pantalla. */
function placeOf(photo: Size, crop: Crop): CSSProperties {
  return {
    left: `${(-crop.x / crop.width) * 100}%`,
    top: `${(-crop.y / crop.height) * 100}%`,
    width: `${(photo.width / crop.width) * 100}%`,
    height: `${(photo.height / crop.height) * 100}%`,
  }
}

type OnDrag = (frame: Size, before: Grip, after: Grip) => void

/** Sigue a uno o dos dedos, o al ratón. Con un tercero no hace nada. */
function useFingers(onDrag: OnDrag) {
  const frame = useRef<HTMLDivElement>(null)
  const fingers = useRef(new Map<number, Point>())
  const pointOf = ({ clientX, clientY }: PointerEvent, box: DOMRect) => ({
    x: clientX - box.left,
    y: clientY - box.top,
  })

  const handlers = {
    onPointerDown: (event: PointerEvent) => {
      if (event.button !== 0 || fingers.current.size === 2 || !frame.current) return
      // Aunque el dedo se salga de la foto, sigue moviéndola.
      event.currentTarget.setPointerCapture(event.pointerId)
      const box = frame.current.getBoundingClientRect()
      fingers.current.set(event.pointerId, pointOf(event, box))
    },
    onPointerMove: (event: PointerEvent) => {
      if (!fingers.current.has(event.pointerId) || !frame.current) return
      const box = frame.current.getBoundingClientRect()
      const before = gripOf([...fingers.current.values()])
      fingers.current.set(event.pointerId, pointOf(event, box))
      onDrag(box, before, gripOf([...fingers.current.values()]))
    },
    onLostPointerCapture: (event: PointerEvent) => fingers.current.delete(event.pointerId),
  }
  return { frame, handlers }
}

function gripOf([first = { x: 0, y: 0 }, second = first]: readonly Point[]): Grip {
  return {
    x: (first.x + second.x) / 2,
    y: (first.y + second.y) / 2,
    spread: Math.hypot(first.x - second.x, first.y - second.y),
  }
}
