import { expect, test, vi } from 'vitest'

import type { FilePart } from '../../lib/api'
import { FileParts } from './file-parts'

const PART: FilePart = { bytes: new Uint8Array(3), total: 3 }
const settled = () => new Promise((resolve) => setTimeout(resolve))

test('si una parte no llega, avisa una vez y espera a que se le pida repetirla', async () => {
  const cause = new Error('sin conexión')
  const read = vi.fn<() => Promise<FilePart>>()
  read.mockRejectedValueOnce(cause).mockRejectedValueOnce(cause).mockResolvedValue(PART)
  const onLost = vi.fn()
  const parts = new FileParts(read, onLost)
  const { signal } = new AbortController()
  const pending = parts.bring(signal, [10, 20])
  await settled()
  expect(read.mock.calls).toEqual([[signal, [10, 20]]])
  expect(onLost.mock.calls).toEqual([[cause]])

  parts.retry()
  await settled()
  expect(onLost).toHaveBeenCalledTimes(2)
  parts.retry()
  expect(await pending).toBe(PART)
  expect(read).toHaveBeenCalledTimes(3)
})

test('al repetir, se piden todas las que faltaban, y solo una vez', async () => {
  const read =
    vi.fn<(signal: AbortSignal, range?: readonly [number, number]) => Promise<FilePart>>()
  read.mockRejectedValueOnce(new Error()).mockRejectedValueOnce(new Error()).mockResolvedValue(PART)
  const parts = new FileParts(read, vi.fn())
  const { signal } = new AbortController()
  const all = Promise.all([parts.bring(signal, [0, 1]), parts.bring(signal, [1, 2])])
  await settled()
  parts.retry()
  parts.retry()
  await all
  expect(read.mock.calls.slice(2)).toEqual([
    [signal, [0, 1]],
    [signal, [1, 2]],
  ])
})

test('si se ha cerrado, ni avisa ni espera', async () => {
  const cancel = new AbortController()
  const cause = new DOMException('Cancelado', 'AbortError')
  const read = () => {
    cancel.abort()
    return Promise.reject<FilePart>(cause)
  }
  const onLost = vi.fn()
  await expect(new FileParts(read, onLost).bring(cancel.signal)).rejects.toBe(cause)
  expect(onLost).not.toHaveBeenCalled()
})
