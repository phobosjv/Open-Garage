import { useLocation } from 'react-router-dom'

import type { Query } from '../../lib/api'
import { useNoteInHistory } from '../../lib/navigation'

/** De quién son los documentos que se ven al explorar. */
export type Whose = 'all' | 'own' | 'shared'

export const WHOSE_NAMES: Record<Whose, string> = {
  all: 'Todos',
  own: 'De tu taller',
  shared: 'Compartidos',
}

/** Lo mismo para contarlos que para verlos: si no, el número no sería el de la lista. */
export const WHOSE_FILTERS: Record<Whose, Query> = {
  all: {},
  own: { own: true },
  shared: { shared: true },
}

/** Lo que lleva cada enlace a otra categoría, para que lo elegido siga elegido. */
export interface ExploreLocationState {
  whose: Whose
}

/** Va en el historial: al volver de un documento sigue elegido. */
export function useWhose(): [Whose, (whose: Whose) => void] {
  const { state } = useLocation() as { state: Partial<ExploreLocationState> | null }
  const note = useNoteInHistory()
  return [state?.whose ?? 'all', (whose) => note({ whose })]
}
