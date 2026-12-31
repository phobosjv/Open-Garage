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
          to="/administracion/estado"
          title="Estado del sistema"
          note="El espacio libre, los documentos por preparar, los servicios y la versión"
        />
        <Row
          to="/administracion/copias"
          title="Copias de seguridad"
          note="Las que hay, hacer una ahora y restaurar una"
        />
        <Row
          to="/administracion/nombre-y-logo"
          title="Nombre y logo"
          note="El de la aplicación y su logo, que ve cualquiera que abra la dirección"
        />
        <Row
          to="/administracion/registro"
          title="Registro de administración"
          note="Lo que se ha hecho en la administración: qué, sobre qué, quién y cuándo"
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
