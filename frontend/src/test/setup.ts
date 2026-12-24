import { cleanup } from '@testing-library/react'
import { afterEach, beforeEach, vi } from 'vitest'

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
