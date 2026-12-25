import { Link } from 'react-router-dom'

import { Loaded } from '../../components/Loaded'
import { countText, type Category, type DocumentCounts } from '../../lib/categories'
import type { Load } from '../../lib/use-load'
import styles from './explore.module.css'
import type { ExploreLocationState, Whose } from './whose'

interface CategoryListProps {
  label: string
  categories: readonly Category[]
  counts: Load<DocumentCounts>
  whose: Whose
}

/** Unas categorías y cuánto hay en cada una. Sin los números se puede explorar igual. */
export function CategoryList({ label, categories, counts, whose }: CategoryListProps) {
  const state: ExploreLocationState = { whose }
  return (
    <>
      {counts.status === 'failed' && <Loaded from={counts}>{() => null}</Loaded>}
      <ul role="list" aria-label={label} className={styles.list}>
        {categories.map(({ id, name }) => {
          const total = counts.status === 'ready' ? (counts.data.get(id) ?? 0) : null
          return (
            <li key={id}>
              <Link
                to={`/explorar/${id}`}
                state={state}
                aria-label={total === null ? undefined : `${name} ${countText(total)}`}
              >
                <span className={styles.name}>{name}</span>{' '}
                <span className={styles.count}>{total?.toLocaleString('es-ES')}</span>
              </Link>
            </li>
          )
        })}
      </ul>
    </>
  )
}
