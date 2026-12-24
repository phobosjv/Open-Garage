import { useState } from 'react'

import { Button } from '../../components/Button'
import { Dialog } from '../../components/Dialog'
import { SelectField } from '../../components/Field'
import { Loaded } from '../../components/Loaded'
import type { DocumentKind } from '../../lib/api-types'
import { categoryPath, type Category } from '../../lib/categories'
import { DOCUMENT_KIND_NAMES } from '../../lib/documents'
import type { Criteria } from '../../lib/search'
import type { Load } from '../../lib/use-load'

type Filter = Pick<Criteria, 'kind' | 'categoryId'>

interface FilterDialogProps {
  filter: Filter
  categories: Load<Category[]>
  onApply: (filter: Filter) => void
  onClose: () => void
}

export function FilterDialog({ filter, categories, onApply, onClose }: FilterDialogProps) {
  return (
    <Dialog title="Filtrar documentos" onClose={onClose}>
      <Loaded from={categories}>
        {(all) => <FilterFields filter={filter} categories={all} onApply={onApply} />}
      </Loaded>
    </Dialog>
  )
}

interface FilterFieldsProps {
  filter: Filter
  categories: readonly Category[]
  onApply: (filter: Filter) => void
}

function FilterFields({ filter, categories, onApply }: FilterFieldsProps) {
  const [kind, setKind] = useState<string>(filter.kind ?? '')
  const [categoryId, setCategoryId] = useState(filter.categoryId ?? '')
  const paths = categories.map(({ id }) => [id, categoryPath(id, categories)])
  return (
    <>
      <SelectField
        label="Qué es"
        name="kind"
        value={kind}
        onChange={setKind}
        options={{ '': 'Todo', ...DOCUMENT_KIND_NAMES }}
        isOptional
      />
      <SelectField
        label="De qué trata"
        name="category_id"
        value={categoryId}
        onChange={setCategoryId}
        options={{ '': 'Todo', ...Object.fromEntries(paths) }}
        isOptional
      />
      <Button
        onClick={() =>
          onApply({ kind: (kind || null) as DocumentKind | null, categoryId: categoryId || null })
        }
      >
        Ver documentos
      </Button>
    </>
  )
}
