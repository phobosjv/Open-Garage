import { renderToString } from 'react-dom/server'
import { expect, test } from 'vitest'

import { App } from './App'

test('la aplicación se dibuja con su nombre', () => {
  expect(renderToString(<App />)).toContain('Open Garage')
})
