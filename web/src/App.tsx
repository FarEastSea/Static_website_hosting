import {
  MutationCache,
  QueryCache,
  QueryClient,
  QueryClientProvider,
  useQuery,
} from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router'
import { Toaster } from 'sonner'

import { AppShell } from '@/components/app-shell'
import { Skeleton } from '@/components/ui/skeleton'
import { api, ApiError } from '@/lib/api'

const AuditPage = lazy(() =>
  import('@/pages/audit-page').then((module) => ({ default: module.AuditPage })),
)
const DashboardPage = lazy(() =>
  import('@/pages/dashboard-page').then((module) => ({ default: module.DashboardPage })),
)
const LoginPage = lazy(() =>
  import('@/pages/login-page').then((module) => ({ default: module.LoginPage })),
)
const ProfilePage = lazy(() =>
  import('@/pages/profile-page').then((module) => ({ default: module.ProfilePage })),
)
const PublishPage = lazy(() =>
  import('@/pages/publish-page').then((module) => ({ default: module.PublishPage })),
)
const RecyclePage = lazy(() =>
  import('@/pages/recycle-page').then((module) => ({ default: module.RecyclePage })),
)
const SetupPage = lazy(() =>
  import('@/pages/setup-page').then((module) => ({ default: module.SetupPage })),
)
const SiteDetailPage = lazy(() =>
  import('@/pages/site-detail-page').then((module) => ({ default: module.SiteDetailPage })),
)
const SitesPage = lazy(() =>
  import('@/pages/sites-page').then((module) => ({ default: module.SitesPage })),
)
const UsersPage = lazy(() =>
  import('@/pages/users-page').then((module) => ({ default: module.UsersPage })),
)

function handleAuthError(error: Error) {
  if (error instanceof ApiError && error.status === 401) queryClient.setQueryData(['me'], null)
}

export const queryClient = new QueryClient({
  queryCache: new QueryCache({ onError: handleAuthError }),
  mutationCache: new MutationCache({ onError: handleAuthError }),
  defaultOptions: {
    queries: {
      staleTime: 20_000,
      retry: (count, error) => !(error instanceof ApiError && error.status < 500) && count < 2,
    },
  },
})

function Gate() {
  const location = useLocation()
  const setup = useQuery({ queryKey: ['setup'], queryFn: api.setupStatus, staleTime: Infinity })
  const me = useQuery({
    queryKey: ['me'],
    queryFn: api.me,
    enabled: setup.data?.required === false,
    retry: false,
  })
  if (setup.isLoading || (setup.data?.required === false && me.isLoading)) {
    return (
      <div className="mx-auto mt-40 max-w-sm space-y-3 px-6">
        <Skeleton className="h-9 w-36" />
        <Skeleton className="h-44 w-full" />
      </div>
    )
  }
  if (setup.data?.required)
    return location.pathname === '/setup' ? <Outlet /> : <Navigate to="/setup" replace />
  if (location.pathname === '/setup') return <Navigate to={me.data ? '/' : '/login'} replace />
  if (!me.data && location.pathname !== '/login')
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  if (me.data && location.pathname === '/login') return <Navigate to="/" replace />
  return <Outlet />
}

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <Suspense
        fallback={
          <div className="p-8">
            <Skeleton className="h-96 w-full" />
          </div>
        }
      >
        <Routes>
          <Route element={<Gate />}>
            <Route path="/setup" element={<SetupPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route element={<AppShell />}>
              <Route index element={<DashboardPage />} />
              <Route path="sites" element={<SitesPage />} />
              <Route path="sites/:slug" element={<SiteDetailPage />} />
              <Route path="publish" element={<PublishPage />} />
              <Route path="recycle" element={<RecyclePage />} />
              <Route path="users" element={<UsersPage />} />
              <Route path="audit" element={<AuditPage />} />
              <Route path="profile" element={<ProfilePage />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
      <Toaster theme="dark" richColors closeButton position="bottom-right" />
    </QueryClientProvider>
  )
}
