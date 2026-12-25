import { useEffect, useRef, useState } from 'react'

import type { DocumentResponse } from '../../lib/api-types'
import { useFileParts, type FileParts } from './file-parts'
import { listenToZoom } from './gestures'
import { ZoomIn, ZoomOut } from './PageBar'
import { PhotoZoom } from './photo-zoom'
import { Progress, ViewerFrame } from './ViewerFrame'
import styles from './viewer.module.css'

/** Una foto: la dibuja el navegador, ya derecha, y nada habla de páginas (AC-022). */
export function PhotoScreen({ document }: { document: DocumentResponse }) {
  const { parts, bytes, lost, retry } = useFileParts(document)
  const url = usePhotoUrl(parts)
  const { box, photo, zoom, open } = useZoom()
  const [isBroken, setBroken] = useState(false)
  return (
    <ViewerFrame
      document={document}
      footer={
        <>
          <ZoomOut target={zoom} />
          <ZoomIn target={zoom} />
        </>
      }
    >
      <div ref={box} className={styles.box} role="region" aria-label="Foto" tabIndex={0}>
        <div className={styles.photo}>
          {url !== null && !isBroken && (
            <img
              ref={photo}
              src={url}
              alt={document.title}
              onLoad={open}
              onError={() => setBroken(true)}
            />
          )}
        </div>
      </div>
      <Progress
        document={document}
        isDrawn={zoom !== null}
        bytes={bytes}
        failure={isBroken ? 'unreadable' : null}
        lost={lost}
        onRetry={retry}
      />
    </ViewerFrame>
  )
}

/** Se trae entera antes de mostrarla: así se sabe cuánto ha llegado y qué ha fallado. */
function usePhotoUrl(parts: FileParts): string | null {
  const [url, setUrl] = useState<string | null>(null)
  useEffect(() => {
    const cancel = new AbortController()
    let current = ''
    parts.bring(cancel.signal).then(
      ({ bytes }) => {
        current = URL.createObjectURL(new Blob([bytes]))
        setUrl(current)
      },
      () => {}, // solo falla si se ha salido
    )
    return () => {
      cancel.abort()
      URL.revokeObjectURL(current)
    }
  }, [parts])
  return url
}

function useZoom() {
  const box = useRef<HTMLDivElement>(null)
  const photo = useRef<HTMLImageElement>(null)
  const [zoom, setZoom] = useState<PhotoZoom | null>(null)
  const closing = useRef<AbortController | null>(null)
  useEffect(() => () => closing.current?.abort(), [])

  const open = () => {
    if (!box.current || !photo.current) return
    closing.current?.abort()
    closing.current = new AbortController()
    const { signal } = closing.current
    const next = new PhotoZoom(box.current, photo.current, signal)
    listenToZoom(box.current, next, signal)
    setZoom(next)
  }
  return { box, photo, zoom, open }
}
