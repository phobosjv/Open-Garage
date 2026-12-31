import type { RouteObject } from 'react-router-dom'

import { AccountsPage } from '../features/accounts/AccountsPage'
import { NewAccountPage } from '../features/accounts/NewAccountPage'
import { AdminLogPage } from '../features/admin/AdminLogPage'
import { AdminPage } from '../features/admin/AdminPage'
import { BackupsPage } from '../features/admin/BackupsPage'
import { InstallationPage } from '../features/admin/InstallationPage'
import { NewWorkshopPage } from '../features/admin/NewWorkshopPage'
import { SystemStatusPage } from '../features/admin/SystemStatusPage'
import { WorkshopPage } from '../features/admin/WorkshopPage'
import { WorkshopsPage } from '../features/admin/WorkshopsPage'
import { EditCustomerPage, NewCustomerPage } from '../features/customers/CustomerFormPages'
import { CustomerPage } from '../features/customers/CustomerPage'
import { CustomersPage } from '../features/customers/CustomersPage'
import { DocumentPage } from '../features/documents/DocumentPage'
import { EditDocumentPage } from '../features/documents/EditDocumentPage'
import { TrashPage } from '../features/documents/TrashPage'
import { UploadPage } from '../features/documents/UploadPage'
import { ExplorePage } from '../features/explore/ExplorePage'
import { HomePage } from '../features/home/HomePage'
import { SearchPage } from '../features/search/SearchPage'
import { ChangePasswordPage } from '../features/session/ChangePasswordPage'
import { SignInPage } from '../features/session/SignInPage'
import { PhotoPage } from '../features/vehicles/PhotoPage'
import { EditVehiclePage, NewVehiclePage } from '../features/vehicles/VehicleFormPages'
import { VehiclePage } from '../features/vehicles/VehiclePage'
import { ArchivedVehiclesPage, VehiclesPage } from '../features/vehicles/VehiclesPage'
import { ViewerPage } from '../features/viewer/ViewerPage'
import { CrashPage } from './CrashPage'
import { MainMenu, SignOutButton } from './MainMenu'
import { NotFoundPage } from './NotFoundPage'
import { RequireRole } from './RequireRole'
import { RequireSession, Root } from './Root'
import { VERSION } from '../version'

export const routes: RouteObject[] = [
  {
    element: <Root />,
    errorElement: <CrashPage />,
    children: [
      { path: '/entrar', element: <SignInPage /> },
      {
        element: <RequireSession />,
        children: [
          { path: '/', element: <HomePage menu={<MainMenu />} webVersion={VERSION} /> },
          {
            path: '/cuenta/contrasena',
            element: <ChangePasswordPage signOut={<SignOutButton />} />,
          },
          { path: '/buscar', element: <SearchPage /> },
          { path: '/explorar/:id?', element: <ExplorePage /> },
          { path: '/coches', element: <VehiclesPage /> },
          { path: '/coches/archivados', element: <ArchivedVehiclesPage /> },
          { path: '/coches/nuevo', element: <NewVehiclePage /> },
          { path: '/coches/:id', element: <VehiclePage /> },
          { path: '/coches/:id/editar', element: <EditVehiclePage /> },
          { path: '/coches/:id/foto', element: <PhotoPage /> },
          { path: '/clientes', element: <CustomersPage /> },
          { path: '/clientes/nuevo', element: <NewCustomerPage /> },
          { path: '/clientes/:id', element: <CustomerPage /> },
          { path: '/clientes/:id/editar', element: <EditCustomerPage /> },
          { path: '/documentos/subir', element: <UploadPage /> },
          { path: '/documentos/:id', element: <DocumentPage /> },
          { path: '/documentos/:id/editar', element: <EditDocumentPage /> },
          { path: '/documentos/:id/ver', element: <ViewerPage /> },
          { path: '/papelera', element: <TrashPage /> },
          {
            path: '/cuentas',
            element: <RequireRole roles={['owner', 'admin']} />,
            children: [
              { index: true, element: <AccountsPage /> },
              { path: 'nueva', element: <NewAccountPage /> },
            ],
          },
          {
            path: '/administracion',
            element: <RequireRole roles={['admin']} />,
            children: [
              { index: true, element: <AdminPage /> },
              { path: 'talleres', element: <WorkshopsPage /> },
              { path: 'talleres/nuevo', element: <NewWorkshopPage /> },
              { path: 'talleres/:id', element: <WorkshopPage /> },
              { path: 'estado', element: <SystemStatusPage webVersion={VERSION} /> },
              { path: 'copias', element: <BackupsPage /> },
              { path: 'nombre-y-logo', element: <InstallationPage /> },
              { path: 'registro', element: <AdminLogPage /> },
            ],
          },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]
