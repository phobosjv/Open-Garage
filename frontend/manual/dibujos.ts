/** Lo que sale en las capturas, dibujado: así no llevan fotos, matrículas ni documentos de nadie. */

import type { Browser } from '@playwright/test'

import type { PickedFile } from '../e2e/photos'

const HATCHBACK =
  'M90 560q-14 0-14-20v-60q2-44 60-56l150-26q90-92 176-104 130-16 250 4 66 12 130 96l84 22q38 10 42 54v60q0 30-22 30z'
const HATCHBACK_GLASS = [
  'M322 398q66-66 146-76l22 0-6 88-160 6q-14-2-2-18z',
  'M516 320q96-6 178 10 46 12 84 66 4 12-12 12l-256 2z',
]
const VAN =
  'M90 560q-14 0-14-20v-80q4-50 56-62l110-26q66-108 128-120 30-6 90-6h440q48 0 48 50v234q0 30-22 30z'
const VAN_GLASS = ['M262 372q58-84 106-90l70-2v98l-172 4q-10-2-4-10z', 'M466 280h112v98H466z']

export interface CarDrawing {
  color: string
  shape: 'hatchback' | 'van'
}

/** Un coche de perfil en un garaje. Con otro `size`, sobra pared: hay que encuadrarlo. */
export async function drawCar(
  browser: Browser,
  { color, shape }: CarDrawing,
  size = { width: 1200, height: 900 },
): Promise<PickedFile> {
  const [body, glass] = shape === 'van' ? [VAN, VAN_GLASS] : [HATCHBACK, HATCHBACK_GLASS]
  const svg = `<svg viewBox="0 0 960 720" preserveAspectRatio="xMidYMid meet"
      width="${size.width}" height="${size.height}" xmlns="http://www.w3.org/2000/svg">
    <rect x="-960" y="-720" width="2880" height="1350" fill="#cfd8dc"/>
    <path d="M-960 90h2880M-960 200h2880M-960 310h2880M-960 420h2880" stroke="#bcc8cd" stroke-width="5"/>
    <rect x="-960" y="600" width="2880" height="900" fill="#8d9aa1"/>
    <g transform="translate(43 104) scale(.836)">
    <ellipse cx="523" cy="630" rx="450" ry="20" fill="#5d6a72"/>
    <path d="${body}" fill="${color}" stroke="#16232d" stroke-width="6"/>
    ${glass.map((path) => `<path d="${path}" fill="#33485a"/>`).join('')}
    <path d="M84 500h820" stroke="#16232d" stroke-opacity=".25" stroke-width="5"/>
    <rect x="78" y="448" width="42" height="26" rx="8" fill="#ffe9a8"/>
    <rect x="${shape === 'van' ? 838 : 868}" y="430" width="22" height="44" rx="6" fill="#ab1f17"/>
    ${[250, 770].map(drawWheel).join('')}
    </g>
  </svg>`
  const screen = { viewport: size, deviceScaleFactor: 1, isMobile: false, hasTouch: false }
  const page = await browser.newPage(screen)
  await page.setContent(`<style>body{margin:0}svg{display:block}</style>${svg}`)
  const buffer = await page.screenshot({ type: 'jpeg', quality: 90 })
  await page.close()
  return { name: 'coche.jpg', mimeType: 'image/jpeg', buffer }
}

function drawWheel(x: number): string {
  const spokes = [0, 60, 120].map(
    (turn) => `<path d="M${x - 42} 560h84" transform="rotate(${turn} ${x} 560)"/>`,
  )
  return `<circle cx="${x}" cy="560" r="76" fill="#22313b"/>
    <circle cx="${x}" cy="560" r="48" fill="#dfe6e9"/>
    <g stroke="#7f8d95" stroke-width="9">${spokes.join('')}</g>
    <circle cx="${x}" cy="560" r="11" fill="#22313b"/>`
}

const BELT = `<svg viewBox="0 0 520 430" width="430" xmlns="http://www.w3.org/2000/svg"
    font-family="Arial" font-size="17" fill="none" stroke="#222">
  <path d="M150 62q-52 40-44 98l58 170q16 62 74 52 44-8 46-54l54-86q26-20 12-52l-62-100q-60-76-138-28z" stroke-width="9"/>
  <g stroke-width="4" fill="#eee">
    <circle cx="206" cy="108" r="66"/><circle cx="306" cy="216" r="32"/>
    <circle cx="136" cy="246" r="28"/><circle cx="234" cy="334" r="40"/>
  </g>
  <g stroke-width="2"><path d="M272 100h96M338 216h40M108 246H70M274 340h96"/></g>
  <g fill="#222" stroke="none">
    <text x="374" y="106">Árbol de levas</text><text x="384" y="222">Tensor</text>
    <text x="6" y="238">Bomba</text><text x="6" y="258">de agua</text>
    <text x="376" y="346">Cigüeñal</text><circle cx="206" cy="52" r="7"/><circle cx="234" cy="304" r="6"/>
  </g></svg>`

const GUIDE = [
  `<h1>Cambio de la correa de distribución</h1>
   <p>Antes de empezar, desconecta la batería y espera a que el motor esté frío.</p>
   <h2>Qué hace falta</h2>
   <ul><li>Correa y tensor nuevos</li><li>Útiles para bloquear el árbol de levas y el cigüeñal</li>
   <li>Llave dinamométrica</li><li>Gato y borriqueta</li></ul>
   <h2>Orden de trabajo</h2>
   <ol><li>Quitar las tapas</li><li>Marcar las posiciones</li><li>Aflojar el tensor</li>
   <li>Montar la correa nueva</li><li>Comprobar</li></ol>`,
  `<h1>Marcar las posiciones</h1>
   <p>Gira el motor a mano hasta que coincidan las dos marcas. No lo muevas después.</p>${BELT}
   <p>Si la correa se va a cambiar, cambia también el tensor y la bomba de agua.</p>`,
  `<h1>Aflojar el tensor</h1>
   <p>Afloja la tuerca del tensor sin quitarla. La correa sale primero por el tensor y después por la
   bomba de agua.</p>
   <p>Comprueba que no queda aceite en los piñones: una correa manchada dura mucho menos.</p>`,
  `<h1>Montar la correa y comprobar</h1>
   <p>Empieza por el cigüeñal y termina por el tensor. Da dos vueltas completas a mano y mira que las
   marcas vuelven a coincidir.</p>
   <p>Apunta los kilómetros y la fecha.</p>`,
]

/** Una guía de cuatro páginas. No lleva medidas ni pares: nadie debe tomarla por una de verdad. */
export async function drawGuide(browser: Browser): Promise<PickedFile> {
  const page = await browser.newPage()
  const sheets = GUIDE.map((sheet) => `<section>${sheet}<footer>Guía inventada</footer></section>`)
  await page.setContent(`<html lang="es"><style>
    @page { size: A4; margin: 0 }
    body { margin: 0; color: #222; font: 17pt/1.5 Arial, sans-serif }
    section { position: relative; height: 296mm; padding: 22mm 20mm; box-sizing: border-box }
    section + section { break-before: page }
    h1 { font-size: 27pt; line-height: 1.2; margin: 0 0 8mm } h2 { font-size: 19pt }
    svg { display: block; margin: 8mm auto }
    footer { position: absolute; bottom: 14mm; color: #666; font-size: 12pt }
  </style>${sheets.join('')}</html>`)
  const buffer = await page.pdf({ preferCSSPageSize: true })
  await page.close()
  return { name: 'Correa de distribución.pdf', mimeType: 'application/pdf', buffer }
}
