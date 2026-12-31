import { useSyncExternalStore } from 'react'

import { fieldError, request, toApiError } from './api'
import type { InstallationResponse } from './api-types'

/** El nombre de la aplicación y su logo, los que haya puesto quien la administra (ADR-0026). */
export interface Installation {
  name: string
  logoUrl: string | null
  iconUrl: string | null
}

/** El del programa. Es el de partida, y el que se dice si nunca ha llegado otro (ADM-R006). */
export const PROGRAM_NAME = 'Open Garage'
export const AS_INSTALLED: Installation = { name: PROGRAM_NAME, logoUrl: null, iconUrl: null }

/** El logo de Open Garage y su icono, que lleva la web: salen cuando no hay logo propio (ADR-0027). */
export const OPEN_GARAGE_LOGO = '/logo-open-garage.png'
export const OPEN_GARAGE_ICON = '/icons/icon-192.png'

const MEMORY = 'instalacion'
/** Las imágenes solo vienen de aquí. Lo que diga otra cosa no lo ha guardado esta web. */
const IMAGES = '/api/v1/installation/'
const TOO_HEAVY = 'El logo ocupa demasiado. Prueba con una imagen más sencilla'

export function installationOf(response: InstallationResponse): Installation {
  return { name: response.name, logoUrl: response.logo_url, iconUrl: response.icon_url }
}

/** Verlo no exige sesión: se pide también antes de entrar (IDN-R018). Lo cambia el `admin`. */
export const installationApi = {
  get: (signal?: AbortSignal) => request<InstallationResponse>('GET', '/installation', { signal }),
  rename: (name: string) =>
    request<InstallationResponse>('PATCH', '/installation', { body: { name } }),
  /** El PNG que sale de `logoPngOf`. */
  putLogo: async (logo: Blob) => {
    try {
      return await request<InstallationResponse>('PUT', '/installation/logo', { body: logo })
    } catch (cause) {
      throw explained(cause)
    }
  },
  removeLogo: () => request<void>('DELETE', '/installation/logo'),
}

/** Si lo rechaza nginx, no llega en el formato de la API: se dice lo mismo que diría ella. */
function explained(cause: unknown): unknown {
  return toApiError(cause).status === 413 ? fieldError('logo', TOO_HEAVY) : cause
}

/**
 * Lo que se ve, y lo que recuerda el dispositivo para la próxima vez: el nombre y las direcciones
 * de las imágenes, que no son de nadie.
 */
export class InstallationStore {
  private current = remembered() ?? AS_INSTALLED
  private readonly listeners = new Set<() => void>()

  readonly read = () => this.current

  readonly subscribe = (listener: () => void) => {
    this.listeners.add(listener)
    return () => this.listeners.delete(listener)
  }

  /** Pide el de ahora. Si no llega, sigue con el que tenía (AC-108). */
  readonly load = async () => {
    try {
      this.note(installationOf(await installationApi.get()))
    } catch {
      // Sin él la web funciona igual: solo dice otro nombre.
    }
  }

  /** Ha llegado otro: se ve en el acto, y se recuerda. */
  readonly note = (installation: Installation) => {
    this.current = installation
    try {
      localStorage.setItem(MEMORY, JSON.stringify(installation))
    } catch {
      // El navegador no deja guardar nada: la próxima vez se verá cuando llegue.
    }
    for (const listener of this.listeners) listener()
  }
}

export const installation = new InstallationStore()

/** El que ha llegado; si aún no, el que recuerda el dispositivo; si tampoco, «Open Garage». */
export function useInstallation(): Installation {
  return useSyncExternalStore(installation.subscribe, installation.read, installation.read)
}

/**
 * Al abrir la web. Lo recordado se pone en la pestaña antes de dibujar nada, para que no asome otro
 * nombre (AC-107). Después se pide el de ahora, y el icono lo sigue cuando cambia.
 */
export function startInstallation(store = installation): Promise<void> {
  document.title = store.read().name
  showIcon(store.read())
  store.subscribe(() => showIcon(store.read()))
  return store.load()
}

/** Con logo propio, su icono. Sin él, el de Open Garage. */
function showIcon({ iconUrl }: Installation) {
  const link = document.querySelector<HTMLLinkElement>('link[rel="icon"]')
  if (!link) return
  link.type = 'image/png'
  link.href = iconUrl ?? OPEN_GARAGE_ICON
}

/** Nada si no lo ha visto nunca, o si lo guardado no tiene sentido. */
function remembered(): Installation | null {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(MEMORY) ?? 'null')
    return isInstallation(saved) ? saved : null
  } catch {
    return null
  }
}

function isInstallation(value: unknown): value is Installation {
  if (typeof value !== 'object' || value === null) return false
  const { name, logoUrl, iconUrl } = value as Record<string, unknown>
  const isImage = (url: unknown) =>
    url === null || (typeof url === 'string' && url.startsWith(IMAGES))
  return typeof name === 'string' && name !== '' && isImage(logoUrl) && isImage(iconUrl)
}
