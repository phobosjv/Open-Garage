import { cleanup, configure } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

// Lo que se espera ver tiene el mismo margen que las pruebas: se comprueba que sale, no cuánto tarda.
configure({ asyncUtilTimeout: 10_000 })

beforeEach(() => {
  // jsdom no dibuja: no tiene nada que desplazar.
  window.scrollTo = vi.fn()
  // Tampoco abre ventanas. Que retengan el teclado y lo devuelvan se comprueba con Playwright.
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function () {
    this.open = false
  }
})

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})
