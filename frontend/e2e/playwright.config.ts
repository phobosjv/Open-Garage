import { defineConfig, devices } from '@playwright/test'

/** Dónde está la web que se comprueba. Tiene que ser una instalación con datos inventados. */
const baseURL = process.env.E2E_BASE_URL ?? 'http://127.0.0.1:8080'
/** Con «chrome» usa el que ya hay instalado, sin descargar ninguno. */
const channel = process.env.E2E_CHANNEL

const everyBrowser = [
  { name: 'firefox', use: devices['Desktop Firefox'] },
  { name: 'iphone', use: devices['iPhone 15'] },
]

/**
 * Cambian el nombre y el logo de toda la instalación, que los demás esperan ver como al instalarla.
 * Van después de todos, en su propio proyecto. Para pasar solo estos:
 * `--project=instalacion --no-deps`.
 */
const BRANDING = /installation\.spec\.ts/
const usual = [
  { name: 'movil', use: { ...devices['Pixel 7'], channel } },
  { name: 'ordenador', use: { ...devices['Desktop Chrome'], channel } },
  ...(process.env.E2E_BROWSERS === 'all' ? everyBrowser : []),
].map((project) => ({ ...project, testIgnore: BRANDING }))

export default defineConfig({
  testDir: '.',
  outputDir: '../test-results',
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  workers: 2,
  // Con margen: aquí se comprueba qué hace, no cuánto tarda, y un equipo ocupado va a tirones.
  timeout: 60_000,
  expect: { timeout: 15_000 },
  reporter: 'list',
  // Nunca guarda la pantalla ni lo que se envía: llevan contraseñas, aunque sean inventadas.
  use: { baseURL, locale: 'es-ES', trace: 'off', screenshot: 'off', video: 'off' },
  projects: [
    ...usual,
    {
      name: 'instalacion',
      testMatch: BRANDING,
      dependencies: usual.map(({ name }) => name),
      use: { ...devices['Pixel 7'], channel },
    },
  ],
})
