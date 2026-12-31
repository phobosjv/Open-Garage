import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { App } from './App'
import { startInstallation } from './lib/installation'
import './styles/global.css'

const container = document.getElementById('root')
if (!container) {
  throw new Error('No se encontró el elemento raíz')
}

// Lo recordado se ve desde el principio. Después se pide el nombre y el logo de ahora (ADM-R006).
void startInstallation()

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
)
