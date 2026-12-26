import { ButtonLink } from '../../components/Button'
import { CustomerList } from '../../components/CustomerRows'
import { Page } from '../../components/Page'

export function CustomersPage() {
  return (
    <Page
      title="Tus clientes"
      parent="/"
      footer={
        <ButtonLink look="main" to="/clientes/nuevo">
          Añadir cliente
        </ButtonLink>
      }
    >
      <CustomerList />
    </Page>
  )
}
