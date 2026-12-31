import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'
import { VERSION } from './version'

// AC-006: la web y el servidor llevan la misma en cada commit. Las pruebas se lanzan desde
// frontend/, también en la CI.
const SERVER = resolve(process.cwd(), '../backend/src/app/version.py')

describe('la versión', () => {
  it('es la misma que la del servidor', () => {
    const server = readFileSync(SERVER, 'utf-8')

    expect(/^VERSION = "([^"]*)"$/m.exec(server)?.[1]).toBe(VERSION)
  })

  it('es una fecha, con .2 si es la segunda del día', () => {
    const [, year, month, day] = /^(\d{4})\.(\d{2})\.(\d{2})(?:\.[2-9])?$/.exec(VERSION) ?? []
    const date = new Date(`${year}-${month}-${day}T00:00:00Z`)

    expect(date.toISOString().slice(0, 10)).toBe(`${year}-${month}-${day}`)
  })
})
