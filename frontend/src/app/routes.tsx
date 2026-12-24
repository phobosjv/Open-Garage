import type { RouteObject } from 'react-router-dom'

import { HomePage } from '../features/home/HomePage'
import { ChangePasswordPage } from '../features/session/ChangePasswordPage'
import { SignInPage } from '../features/session/SignInPage'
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
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]
