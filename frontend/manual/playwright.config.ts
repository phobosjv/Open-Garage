import { defineConfig } from '@playwright/test'

/** Dónde se hacen las capturas. Tiene que ser una instalación de prueba: crea un taller inventado. */
const baseURL = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8080'
/** Con «chrome» usa el que ya hay instalado, sin descargar ninguno. */
const channel = process.env.E2E_CHANNEL

export default defineConfig({
  testDir: '.',
  outputDir: '../test-results',
  workers: 1,
  // Cada fallo empieza otro taller: mejor parar en el primero.
  maxFailures: 1,
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: 'list',
  use: { baseURL, channel, locale: 'es-ES', colorScheme: 'light' },
  projects: [
    {
      name: 'capturas',
      testMatch: 'capturas*.spec.ts',
      use: {
        viewport: { width: 390, height: 780 },
        deviceScaleFactor: 2,
        isMobile: true,
        hasTouch: true,
      },
    },
    { name: 'pdf', testMatch: 'pdf.spec.ts', dependencies: ['capturas'] },
  ],
})
