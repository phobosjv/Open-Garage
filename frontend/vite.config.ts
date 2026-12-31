import { globSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

import react from '@vitejs/plugin-react'
import type { Plugin } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'
import { defineConfig } from 'vitest/config'

const API = 'http://localhost:8000'

const PDFJS = join(import.meta.dirname, 'node_modules/pdfjs-dist')
const { version } = JSON.parse(readFileSync(join(PDFJS, 'package.json'), 'utf8')) as {
  version: string
}
/** Lleva la versión porque el navegador guarda un año lo que hay en `assets/`. */
const PDFJS_FOLDER = `assets/pdfjs-${version}`
/** Lo que pide por su nombre según lo que lleve cada PDF: letras, tablas, iconos y descodificadores. */
const PDFJS_FILES = [
  'LICENSE',
  'cmaps/*',
  'iccs/*',
  'standard_fonts/*',
  'wasm/LICENSE*',
  'wasm/*_nowasm_fallback.js',
  'web/images/annotation-*.svg',
]

function pdfjsFiles(): Plugin {
  return {
    name: 'pdfjs-files',
    config: (_, { command }) => {
      // Mientras se desarrolla, Vite los sirve desde donde están.
      const url = command === 'build' ? `/${PDFJS_FOLDER}` : '/node_modules/pdfjs-dist'
      return { define: { __PDFJS_URL__: JSON.stringify(url) } }
    },
    generateBundle() {
      for (const path of globSync(PDFJS_FILES, { cwd: PDFJS })) {
        const fileName = `${PDFJS_FOLDER}/${path.replaceAll('\\', '/')}`
        this.emitFile({ type: 'asset', fileName, source: readFileSync(join(PDFJS, path)) })
      }
    },
  }
}

/**
 * La página se pide siempre al servidor, y la copia guardada solo se usa si no contesta. Al revés,
 * la primera vez que se abre tras instalar una versión nueva saldría la vieja.
 *
 * Se copia tal cual dentro del «service worker»: no puede usar nada de fuera de la función.
 */
const pageFromServer = async ({ request }: { request: Request }) => {
  try {
    return await fetch(request, { signal: AbortSignal.timeout(5000) })
  } catch {
    const copy = await caches.match('/index.html', { ignoreSearch: true })
    return copy ?? Response.error()
  }
}

export default defineConfig({
  build: {
    // Un icono metido dentro de los estilos no lo deja cargar la política de contenido.
    assetsInlineLimit: 0,
    rollupOptions: {
      output: {
        // nginx no sabe que un .mjs es código, y el navegador se negaría a ejecutarlo.
        assetFileNames: ({ names }) =>
          names.some((name) => name.endsWith('.mjs'))
            ? 'assets/[name]-[hash].js'
            : 'assets/[name]-[hash][extname]',
      },
    },
  },
  plugins: [
    react(),
    pdfjsFiles(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: false,
      workbox: {
        // El logo de Open Garage y su icono, que salen mientras no haya otro (ADR-0027). Los iconos
        // grandes los pide el móvil al instalarla.
        globPatterns: [
          'index.html',
          'assets/*.{js,css,woff2}',
          'logo-open-garage.png',
          'icons/icon-192.png',
        ],
        // El visor se descarga al abrir el primer documento, no al entrar (AC-603).
        globIgnores: ['assets/pdf*'],
        // Sin esto, «/» saldría siempre de la copia guardada, sin preguntar al servidor.
        directoryIndex: null,
        navigateFallback: null,
        runtimeCaching: [
          {
            // Sin las excepciones, al abrir un PDF en otra pestaña saldría la web en su lugar, o se
            // quedaría a medias a los 5 segundos.
            urlPattern: ({ request, url }) =>
              request.mode === 'navigate' &&
              !url.pathname.startsWith('/api/') &&
              !url.pathname.endsWith('.pdf'),
            handler: pageFromServer,
          },
        ],
      },
    }),
  ],
  server: {
    port: 5173,
    proxy: { '/api': API },
  },
  preview: {
    port: 4173,
    proxy: { '/api': API },
  },
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'],
    setupFiles: ['src/test/setup.ts'],
    // Con margen: un equipo ocupado va a tirones, y aquí se comprueba qué hace, no cuánto tarda.
    testTimeout: 15_000,
    restoreMocks: true,
  },
})
