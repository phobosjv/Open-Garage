import { Page } from '../../components/Page'
import { Row, Rows } from '../../components/Rows'

export function AdminPage() {
  return (
    <Page title="Administración" parent="/">
      <Rows>
        <Row
          to="/administracion/talleres"
          title="Talleres"
          note="Crear un taller con su responsable, y los que ya hay"
        />
        <Row
          file="/manual-de-administracion.pdf"
          title="Manual de administración"
          note="En PDF. Instalar el servidor, abrirlo a otros equipos, hacer copias y actualizarlo"
        />
      </Rows>
    </Page>
  )
}
