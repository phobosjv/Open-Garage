import type { RouteObject } from 'react-router-dom'

import { HomePage } from '../features/home/HomePage'
import { SearchPage } from '../features/search/SearchPage'
import { ChangePasswordPage } from '../features/session/ChangePasswordPage'
import { SignInPage } from '../features/session/SignInPage'
import { PhotoPage } from '../features/vehicles/PhotoPage'
import { EditVehiclePage, NewVehiclePage } from '../features/vehicles/VehicleFormPages'
import { VehiclePage } from '../features/vehicles/VehiclePage'
import { ArchivedVehiclesPage, VehiclesPage } from '../features/vehicles/VehiclesPage'
import { CrashPage } from './CrashPage'
import { MainMenu, SignOutButton } from './MainMenu'
import { NotFoundPage } from './NotFoundPage'
import { RequireSession, Root } from './Root'

export const routes: RouteObject[] = [
  {
    element: <Root />,
    errorElement: <CrashPage />,
    children: [
      { path: '/entrar', element: <SignInPage /> },
      {
        element: <RequireSession />,
        children: [
          { path: '/', element: <HomePage menu={<MainMenu />} /> },
          {
            path: '/cuenta/contrasena',
            element: <ChangePasswordPage signOut={<SignOutButton />} />,
          },
          { path: '/buscar', element: <SearchPage /> },
          { path: '/coches', element: <VehiclesPage /> },
          { path: '/coches/archivados', element: <ArchivedVehiclesPage /> },
          { path: '/coches/nuevo', element: <NewVehiclePage /> },
          { path: '/coches/:id', element: <VehiclePage /> },
          { path: '/coches/:id/editar', element: <EditVehiclePage /> },
          { path: '/coches/:id/foto', element: <PhotoPage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]
