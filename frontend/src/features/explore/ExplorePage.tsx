import { useCallback } from 'react'
import { useParams } from 'react-router-dom'

import { ButtonLink } from '../../components/Button'
import { Loaded } from '../../components/Loaded'
import { Page } from '../../components/Page'
import {
  categoriesDownTo,
  countDocuments,
  loadCategories,
  subcategoriesOf,
  type Category,
  type DocumentCounts,
} from '../../lib/categories'
import { useLoad, type Load } from '../../lib/use-load'
import { CategoryDocuments } from './CategoryDocuments'
import { CategoryList } from './CategoryList'
import styles from './explore.module.css'
import { useWhose, WHOSE_FILTERS, type ExploreLocationState, type Whose } from './whose'
import { WhoseField } from './WhoseField'

/** De una categoría a otra solo cambia la dirección: el árbol y los números se piden una vez. */
export function ExplorePage() {
  const { id } = useParams()
  const [whose, setWhose] = useWhose()
  const { loaded } = useLoad(loadCategories)
  const { loaded: counts } = useLoad(
    useCallback((signal: AbortSignal) => countDocuments(WHOSE_FILTERS[whose], signal), [whose]),
  )
  if (loaded.status !== 'ready') {
    return (
      <Page title="Explorar" parent="/">
        <Loaded from={loaded}>{() => null}</Loaded>
      </Page>
    )
  }
  const level = { all: loaded.data, counts, whose, onWhose: setWhose }
  if (id === undefined) return <MainCategories {...level} />
  const path = categoriesDownTo(id, loaded.data)
  const category = path.at(-1)
  if (!category) return <NoSuchCategory />
  // Con `key`, cada una es otra pantalla: empieza arriba y se anuncia su título.
  return <OneCategory key={id} category={category} above={path.slice(0, -1)} {...level} />
}

interface LevelProps {
  all: readonly Category[]
  counts: Load<DocumentCounts>
  whose: Whose
  onWhose: (whose: Whose) => void
}

function MainCategories({ all, counts, whose, onWhose }: LevelProps) {
  return (
    <Page title="Explorar" parent="/">
      <WhoseField value={whose} onChange={onWhose} />
      <CategoryList
        label="Categorías"
        categories={subcategoriesOf(null, all)}
        {...{ counts, whose }}
      />
    </Page>
  )
}

interface OneCategoryProps extends LevelProps {
  category: Category
  /** Las que tiene por encima, desde la principal. */
  above: readonly Category[]
}

function OneCategory({ category, above, all, counts, whose, onWhose }: OneCategoryProps) {
  const { id, name, parent_id } = category
  const below = subcategoriesOf(id, all)
  return (
    <Page title={name} parent={parent_id === null ? '/explorar' : `/explorar/${parent_id}`}>
      <Trail above={above} whose={whose} />
      <WhoseField value={whose} onChange={onWhose} />
      {below.length > 0 && (
        <CategoryList label="Subcategorías" categories={below} {...{ counts, whose }} />
      )}
      <CategoryDocuments key={whose} id={id} categories={all} whose={whose} />
    </Page>
  )
}

/** El camino hasta aquí, para volver a cualquier punto. */
function Trail({ above, whose }: { above: readonly Category[]; whose: Whose }) {
  const state: ExploreLocationState = { whose }
  return (
    <nav aria-label="Camino">
      <ol role="list" className={styles.trail}>
        <li>
          <ButtonLink look="action" to="/explorar" state={state}>
            Explorar
          </ButtonLink>
        </li>
        {above.map(({ id, name }) => (
          <li key={id}>
            <ButtonLink look="action" to={`/explorar/${id}`} state={state}>
              {name}
            </ButtonLink>
          </li>
        ))}
      </ol>
    </nav>
  )
}

function NoSuchCategory() {
  return (
    <Page title="Explorar" parent="/explorar">
      <p>Esta categoría ya no existe.</p>
      <ButtonLink look="second" to="/explorar">
        Ver todas las categorías
      </ButtonLink>
    </Page>
  )
}
