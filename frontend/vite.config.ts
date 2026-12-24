import react from '@vitejs/plugin-react'
import { VitePWA } from 'vite-plugin-pwa'
import { defineConfig } from 'vitest/config'

const API = 'http://localhost:8000'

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
  plugins: [
    react(),
    VitePWA({
      registerType: 'autoUpdate',
      manifest: false,
      workbox: {
        globPatterns: ['index.html', 'assets/*.{js,css,woff2}', 'favicon.svg'],
        // Sin esto, «/» saldría siempre de la copia guardada, sin preguntar al servidor.
        directoryIndex: null,
        navigateFallback: null,
        runtimeCaching: [
          {
            // Sin la excepción, al abrir un PDF en otra pestaña saldría la web en su lugar.
            urlPattern: ({ request, url }) =>
              request.mode === 'navigate' && !url.pathname.startsWith('/api/'),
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
