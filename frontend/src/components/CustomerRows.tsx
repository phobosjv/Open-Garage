import { Link } from 'react-router-dom'

import { customersApi, phoneText, type Customer } from '../lib/customers'
import { usePages } from '../lib/use-pages'
import styles from './CustomerRows.module.css'
import { Growing } from './Growing'
import { Icon } from './Icon'
import { Loaded } from './Loaded'

const PAGE_SIZE = 24

const loadPage = (offset: number, signal?: AbortSignal) =>
  customersApi.list(PAGE_SIZE, offset, signal)

interface PickProps {
  /** Para elegir uno. Sin ella, cada nombre lleva a su ficha, con su botón para llamar. */
  onPick?: (customer: Customer) => void
}

/** Todos los clientes del taller, por orden alfabético. */
export function CustomerList({ onPick }: PickProps) {
  const { loaded, more } = usePages(loadPage)
  return (
    <Loaded from={loaded}>
      {(page) =>
        page.total === 0 ? (
          <p>Aún no hay ningún cliente.</p>
        ) : (
          <Growing page={page} more={more}>
            <CustomerRows customers={page.items} onPick={onPick} />
          </Growing>
        )
      }
    </Loaded>
  )
}

export function CustomerRows({
  customers,
  onPick,
}: PickProps & { customers: readonly Customer[] }) {
  return (
    <ul role="list" className={styles.list}>
      {customers.map((customer) => (
        // Con «Ver más», el teclado va al primero nuevo.
        <li key={customer.id} tabIndex={-1}>
          {onPick ? (
            <button type="button" className={styles.main} onClick={() => onPick(customer)}>
              <Description customer={customer} />
            </button>
          ) : (
            <>
              <Link to={`/clientes/${customer.id}`} className={styles.main}>
                <Description customer={customer} />
              </Link>
              <CallLink customer={customer} />
            </>
          )}
        </li>
      ))}
    </ul>
  )
}

function Description({ customer: { name, phone } }: { customer: Customer }) {
  return (
    <>
      <span className={styles.name}>{name}</span>{' '}
      {phone !== null && <span className={styles.small}>{phoneText(phone)}</span>}
    </>
  )
}

/** El botón para llamar. Sin teléfono, nada. */
export function CallLink({ customer: { name, phone } }: { customer: Customer }) {
  if (phone === null) return null
  return (
    <a className={styles.call} href={`tel:${phone}`} aria-label={`Llamar a ${name}`}>
      <Icon name="phone" />
    </a>
  )
}
