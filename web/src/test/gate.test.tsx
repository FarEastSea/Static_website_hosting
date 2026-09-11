import { act, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { App, queryClient } from '@/App'
import { api } from '@/lib/api'

vi.mock('@/pages/setup-page', () => ({ SetupPage: () => <p>SETUP_SCREEN</p> }))
vi.mock('@/pages/login-page', () => ({ LoginPage: () => <p>LOGIN_SCREEN</p> }))
vi.mock('@/pages/dashboard-page', () => ({ DashboardPage: () => <p>DASHBOARD_SCREEN</p> }))
afterEach(() => {
  queryClient.clear()
  vi.unstubAllGlobals()
})

test.each([
  [true, false, '/', 'SETUP_SCREEN'],
  [true, false, '/setup', 'SETUP_SCREEN'],
  [false, false, '/', 'LOGIN_SCREEN'],
  [false, true, '/login', 'DASHBOARD_SCREEN'],
] as const)(
  'Gate required=%s signedIn=%s path=%s',
  async (required, signedIn, path, screenName) => {
    vi.stubGlobal(
      'fetch',
      vi.fn(async (url: string) => {
        if (url.endsWith('/setup/status')) return new Response(JSON.stringify({ required }))
        return signedIn
          ? new Response(
              JSON.stringify({ id: 1, username: 'admin', display_name: '管理员', role: 'admin' }),
            )
          : new Response('{}', { status: 401 })
      }),
    )
    render(
      <MemoryRouter initialEntries={[path]}>
        <App />
      </MemoryRouter>,
    )
    expect(await screen.findByText(screenName)).toBeInTheDocument()
  },
)

test('已登录后管理接口返回 401，清除登录态并跳转登录页', async () => {
  queryClient.setQueryData(['setup'], { required: false })
  queryClient.setQueryData(['me'], {
    id: 1,
    username: 'admin',
    display_name: '管理员',
    role: 'admin',
  })
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('{}', { status: 401 })))
  render(
    <MemoryRouter>
      <App />
    </MemoryRouter>,
  )
  expect(await screen.findByText('DASHBOARD_SCREEN')).toBeInTheDocument()
  await act(async () => {
    await queryClient
      .fetchQuery({ queryKey: ['expired-request'], queryFn: api.overview, retry: false })
      .catch(() => {})
  })
  expect(await screen.findByText('LOGIN_SCREEN')).toBeInTheDocument()
})
