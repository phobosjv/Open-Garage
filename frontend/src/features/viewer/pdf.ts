/**
 * El único fichero que usa pdf.js (ADR-0023). Pesa cientos de KB: llega aparte, al abrir el primer PDF.
 */
import * as pdfjs from 'pdfjs-dist/legacy/build/pdf.mjs'
import workerUrl from 'pdfjs-dist/legacy/build/pdf.worker.min.mjs?url'
// Va detrás de pdf.mjs: usa lo que ese deja preparado.
import { EventBus, PDFLinkService, PDFViewer } from 'pdfjs-dist/legacy/web/pdf_viewer.mjs'

import type { FileParts } from './file-parts'
import { findWords } from './found-words'
import type { Point, Zoomable } from './gestures'
import './pdf.css'

pdfjs.GlobalWorkerOptions.workerSrc = workerUrl

/** Dónde están las letras y las tablas de pdf.js. Lo pone vite.config.ts. */
declare const __PDFJS_URL__: string

/** Con eso empieza un PDF. El resto se pide según haga falta. */
const FIRST_BYTES = 64 * 1024
/** Más grande, un móvil se queda sin memoria. Al ampliar, lo que se ve se dibuja aparte, nítido. */
const MAX_CANVAS_PIXELS = 5 * 2 ** 20
/** Mientras se amplía con los dedos se estira lo ya dibujado. */
const REDRAW_AFTER_MS = 400
const MAX_SCALE = 10
const DOUBLE_TAP_ZOOM = 2.5
/** El ancho de la pantalla, sin pasar de 1,25 veces el tamaño real. */
const FITTED = 'auto'

const OPTIONS = {
  // Solo lo que se ve, no el fichero entero por detrás.
  disableAutoFetch: true,
  disableStream: true,
  // Nada de formularios con código (WEB-R010).
  enableXfa: false,
  // La política de contenido no deja usar WebAssembly: hay otra versión de cada pieza sin él.
  useWasm: false,
  wasmUrl: `${__PDFJS_URL__}/wasm/`,
  cMapUrl: `${__PDFJS_URL__}/cmaps/`,
  iccUrl: `${__PDFJS_URL__}/iccs/`,
  standardFontDataUrl: `${__PDFJS_URL__}/standard_fonts/`,
}

/** pdf.js lleva sus textos en inglés. Los pocos que se verían los pone `Pdf`. */
const NO_TEXTS = {
  getLanguage: () => 'es',
  getDirection: () => 'ltr',
  get: async () => '',
  translate: async () => {},
  pause: () => {},
  resume: () => {},
}

type PdfDocument = pdfjs.PDFDocumentProxy
type Outline = Awaited<ReturnType<PdfDocument['getOutline']>>

export interface Chapter {
  title: string
  /** 0 en los principales, 1 en los que cuelgan de ellos... */
  level: number
  /** A dónde lleva, como lo entiende pdf.js. Sin él solo es un título. */
  target: string | unknown[] | null
}

export interface PdfOptions {
  /** Donde se dibujan las páginas. Lleva dentro un único `div`. */
  box: HTMLDivElement
  parts: FileParts
  /** Por la que se abre. */
  page: number
  /** Lo que se marca en amarillo. */
  words: readonly string[]
  /** Al cancelarlo, se cierra y suelta la memoria. */
  signal: AbortSignal
  onPage: (page: number) => void
  /** Ya se ve la página en la que se está. */
  onDrawn: () => void
  onBrokenPage: (page: number) => void
}

/** Si el documento está dañado o tiene contraseña, falla con el error de pdf.js. */
export async function openPdf(options: PdfOptions): Promise<Pdf> {
  const { parts, signal } = options
  const first = await parts.bring(signal, [0, FIRST_BYTES])
  const task = pdfjs.getDocument({
    ...OPTIONS,
    range: new RestOfFile(parts, signal, first.total, first.bytes),
  })
  signal.addEventListener('abort', () => void task.destroy())
  const document = await task.promise
  signal.throwIfAborted()
  const pdf = new Pdf(document, options)
  await pdf.isReady
  return pdf
}

/** Lo que pdf.js va necesitando después del principio. */
class RestOfFile extends pdfjs.PDFDataRangeTransport {
  constructor(
    private readonly parts: FileParts,
    private readonly signal: AbortSignal,
    total: number,
    first: Uint8Array,
  ) {
    super(total, first, first.length === total)
  }

  override requestDataRange(begin: number, end: number) {
    this.parts.bring(this.signal, [begin, end]).then(
      ({ bytes }) => this.onDataRange(begin, bytes),
      () => {}, // solo falla si se ha cerrado
    )
  }
}

/** Los enlaces de un documento solo llevan a sus propias páginas (WEB-R010). */
class OwnPagesOnly extends PDFLinkService {
  override addLinkAttributes(link: HTMLAnchorElement, url: string) {
    link.removeAttribute('href')
    link.title = `Este enlace lleva a internet y aquí no se abre: ${url}`
  }
}

export class Pdf implements Zoomable {
  /** Falla si no se puede leer ni la primera página. */
  readonly isReady: Promise<void>
  private readonly viewer: PDFViewer
  private readonly links: OwnPagesOnly
  private readonly marks: Marks
  /** pdf.js redondea, y con los dedos los pasos son muy pequeños: aquí no se pierde ninguno. */
  private exactScale = 1
  private fittedScale = 1

  constructor(
    private readonly document: PdfDocument,
    private readonly options: PdfOptions,
  ) {
    const { box, signal } = options
    const eventBus = new EventBus()
    this.links = new OwnPagesOnly({ eventBus, ignoreDestinationZoom: true })
    // Lo admite, aunque sus tipos no lo digan.
    const closing = { abortSignal: signal }
    this.viewer = new PDFViewer({
      ...closing,
      container: box,
      eventBus,
      linkService: this.links,
      l10n: NO_TEXTS as never, // cumple lo que usa, pero sus tipos piden la clase entera
      annotationMode: pdfjs.AnnotationMode.ENABLE,
      annotationEditorMode: pdfjs.AnnotationEditorType.DISABLE,
      enableAutoLinking: false,
      imageResourcesPath: `${__PDFJS_URL__}/web/images/`,
      maxCanvasPixels: MAX_CANVAS_PIXELS,
      removePageBorders: true,
    })
    this.links.setViewer(this.viewer)
    this.marks = new Marks(box)
    this.isReady = this.show(eventBus)
    this.followSize()
    signal.addEventListener('abort', () => this.close())
  }

  get pages(): number {
    return this.document.numPages
  }

  /** Va a esa página. Si no existe, a la última, y devuelve `false`. */
  goTo(page: number): boolean {
    this.marks.target = null
    this.viewer.currentPageNumber = Math.min(Math.max(page, 1), this.pages)
    return page <= this.pages
  }

  /** Va a esa página y marca en ella, y en las demás, estas palabras. */
  goToFound(page: number, words: readonly string[]): boolean {
    const exists = this.goTo(page)
    this.marks.change(words, this.viewer.currentPageNumber)
    return exists
  }

  async chapters(): Promise<Chapter[]> {
    const outline = (await this.document.getOutline().catch(() => null)) as Outline | null
    return flatten(outline ?? [])
  }

  goToChapter({ target }: Chapter) {
    if (target === null) return
    this.marks.target = null
    void this.links.goToDestination(target)
  }

  zoomBy(factor: number, around?: Point) {
    const { viewer } = this
    const isOurs = Math.abs(this.exactScale - viewer.currentScale) < 0.01
    const wanted = (isOurs ? this.exactScale : viewer.currentScale) * factor
    this.exactScale = Math.min(Math.max(wanted, this.fittedScale / 2), MAX_SCALE)
    viewer.updateScale({
      scaleFactor: this.exactScale / viewer.currentScale,
      drawingDelay: REDRAW_AFTER_MS,
      origin: this.placeOf(around),
    })
  }

  toggleZoom(around: Point) {
    if (this.isFitted) this.zoomBy(DOUBLE_TAP_ZOOM, around)
    else this.fit()
  }

  fit() {
    this.viewer.currentScaleValue = FITTED
    this.fittedScale = this.viewer.currentScale
  }

  private get isFitted(): boolean {
    return this.viewer.currentScaleValue === FITTED
  }

  private show(events: EventBus): Promise<void> {
    const { page, words, onPage, onDrawn, onBrokenPage } = this.options
    events.on('pagechanging', ({ pageNumber }: PageEvent) => onPage(pageNumber))
    events.on('pagerendered', ({ pageNumber, error }: PageEvent) => {
      if (error) onBrokenPage(pageNumber)
      if (pageNumber === this.viewer.currentPageNumber) onDrawn()
    })
    events.on('textlayerrendered', ({ pageNumber, source }: PageEvent) => {
      if (source.textLayer) this.marks.mark(pageNumber, source.textLayer.div)
    })
    return new Promise((resolve, reject) => {
      events.on('pagesinit', () => {
        this.namePages()
        this.fit()
        this.goToFound(page, words)
        resolve()
      })
      this.viewer.setDocument(this.document)
      this.links.setDocument(this.document)
      this.viewer.pagesPromise?.catch(reject)
    })
  }

  /** Para un lector de pantalla. */
  private namePages() {
    for (let page = 1; page <= this.pages; page++) {
      const { div } = this.viewer.getPageView(page - 1) as { div: HTMLElement }
      div.setAttribute('aria-label', `Página ${page}`)
    }
  }

  /** Al girar el móvil, la página sigue ocupando todo el ancho. */
  private followSize() {
    const { box, signal } = this.options
    const resized = new ResizeObserver(() => {
      if (this.isFitted) this.fit()
      else this.viewer.update()
    })
    resized.observe(box)
    signal.addEventListener('abort', () => resized.disconnect())
  }

  /** pdf.js cuenta desde lo que contiene a la caja, no desde la pantalla. */
  private placeOf(around?: Point): [number, number] | undefined {
    if (!around) return undefined
    const { box } = this.options
    const { left, top } = box.getBoundingClientRect()
    return [around.x - left + box.offsetLeft, around.y - top + box.offsetTop]
  }

  private close() {
    this.marks.clear()
    this.viewer.setDocument(null)
    this.links.setDocument(null)
  }
}

interface PageEvent {
  pageNumber: number
  error?: unknown
  source: { textLayer: { div: HTMLElement } | null }
}

function flatten(outline: Outline, level = 0): Chapter[] {
  return outline.flatMap(({ title, dest, items }) => [
    { title, level, target: dest },
    ...flatten(items, level + 1),
  ])
}

/** Las palabras en amarillo. Un navegador que no sepa hacerlo las deja sin marcar. */
class Marks {
  private readonly highlight = 'highlights' in CSS ? new Highlight() : null
  private readonly pages = new Map<number, { root: HTMLElement; found: Range[] }>()
  private words: readonly string[] = []
  /** La página a la que se acaba de ir por lo encontrado: lo primero que haya en ella tiene que verse. */
  target: number | null = null

  constructor(private readonly box: HTMLElement) {
    if (this.highlight) CSS.highlights.set('found', this.highlight)
  }

  mark(page: number, root: HTMLElement) {
    this.unmark(page)
    const found = findWords(root, this.words)
    for (const one of found) this.highlight?.add(one)
    this.pages.set(page, { root, found })
    if (page === this.target) {
      this.target = null
      if (found[0]) this.reveal(found[0])
    }
  }

  change(words: readonly string[], target: number) {
    this.words = words
    this.target = target
    // Sobre una copia: al marcarlas de nuevo cambian de sitio, y no se acabaría nunca.
    for (const [page, { root }] of [...this.pages]) {
      // Las que no se ven, o se están volviendo a dibujar, se marcarán cuando vuelvan.
      if (root.isConnected && !root.hidden) this.mark(page, root)
      else this.unmark(page)
    }
  }

  clear() {
    CSS.highlights?.delete('found')
  }

  private unmark(page: number) {
    for (const old of this.pages.get(page)?.found ?? []) this.highlight?.delete(old)
    this.pages.delete(page)
  }

  /** En una pantalla ancha, o ampliada, la página no cabe entera y lo encontrado puede quedar fuera. */
  private reveal(one: Range) {
    const { left, right, bottom } = one.getBoundingClientRect()
    const box = this.box.getBoundingClientRect()
    if (bottom > box.bottom) this.box.scrollTop += bottom - box.top - (box.height * 2) / 3
    if (left < box.left || right > box.right) {
      this.box.scrollLeft += (left + right - box.left - box.right) / 2
    }
  }
}
