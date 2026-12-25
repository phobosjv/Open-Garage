import type { Fuel, NewModelRequest, VehicleKind } from '../../lib/api-types'
import { textOrNull } from '../../lib/form-values'
import { numberOrNull } from './form-values'

export interface ModelDraft {
  kind: string
  brand: string
  name: string
  year_from: string
  year_to: string
  fuel: string
  displacement_cc: string
  power_cv: string
  engine_code: string
}

export const EMPTY_MODEL: ModelDraft = {
  kind: 'car',
  brand: '',
  name: '',
  year_from: '',
  year_to: '',
  fuel: '',
  displacement_cc: '',
  power_cv: '',
  engine_code: '',
}

export function modelRequestOf(draft: ModelDraft): NewModelRequest {
  const isElectric = draft.fuel === 'electric'
  return {
    kind: draft.kind as VehicleKind,
    brand: draft.brand,
    name: draft.name,
    // Es obligatorio en el formulario: vacío no llega.
    year_from: numberOrNull('year_from', draft.year_from) ?? 0,
    year_to: numberOrNull('year_to', draft.year_to),
    fuel: draft.fuel as Fuel,
    // Al elegir «eléctrico» el campo desaparece, y lo que tuviera ya no cuenta.
    displacement_cc: isElectric ? null : numberOrNull('displacement_cc', draft.displacement_cc),
    power_cv: numberOrNull('power_cv', draft.power_cv),
    engine_code: textOrNull(draft.engine_code),
  }
}
