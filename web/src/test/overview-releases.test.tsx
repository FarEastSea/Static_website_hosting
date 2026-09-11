import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'

import { DashboardPage } from '@/pages/dashboard-page'
import { SiteDetailPage } from '@/pages/site-detail-page'

afterEach(() => vi.unstubAllGlobals())

function mount(page: React.ReactNode, path = '/') {
  return render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter initialEntries={[path]}>
        <Routes>
          <Route path={path === '/' ? '/' : '/sites/:slug'} element={page} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

test('概览只请求一次聚合接口，显示超过一页的站点总数', async () => {
  const fetcher = vi.fn().mockResolvedValue(
    new Response(
      JSON.stringify({
        site_count: 123,
        active_site_count: 101,
        release_count: 250,
        total_size: 1024,
        recent_release_dates: [new Date().toISOString()],
        recent_audit: [],
      }),
    ),
  )
  vi.stubGlobal('fetch', fetcher)
  mount(<DashboardPage />)
  expect(await screen.findByText('123')).toBeInTheDocument()
  expect(screen.getByText('250 个版本')).toBeInTheDocument()
  expect(fetcher).toHaveBeenCalledTimes(1)
  expect(fetcher.mock.calls[0][0]).toBe('/api/v1/overview')
})

test('版本摘要不含清单，打开弹窗才请求清单，失败可以重试', async () => {
  let filesRequests = 0
  const fetcher = vi.fn(async (path: string) => {
    if (path.endsWith('/files')) {
      filesRequests++
      if (filesRequests === 1) return new Response('{}', { status: 503 })
      return new Response(
        JSON.stringify({ files: [{ path: 'index.html', size: 10, sha256: 'abc' }] }),
      )
    }
    if (path.endsWith('/releases'))
      return new Response(
        JSON.stringify([
          {
            id: 1,
            site_id: 1,
            version: 1,
            file_count: 1,
            total_size: 10,
            checksum: 'abcdef123456',
            description: '测试版本',
            created_at: '2026-09-12T00:00:00Z',
          },
        ]),
      )
    return new Response(
      JSON.stringify({
        id: 1,
        slug: 'demo',
        name: '演示',
        description: '',
        is_active: true,
        active_release_id: 1,
        entry_file: 'index.html',
        not_found_mode: '404',
      }),
    )
  })
  vi.stubGlobal('fetch', fetcher)
  mount(<SiteDetailPage />, '/sites/demo')
  const user = userEvent.setup()
  await user.click(await screen.findByRole('tab', { name: '版本时间线' }))
  expect(filesRequests).toBe(0)
  await user.click(await screen.findByText('查看 manifest'))
  expect(await screen.findByText('文件清单加载失败')).toBeInTheDocument()
  await user.click(screen.getByRole('button', { name: /重新加载/ }))
  expect(await screen.findByText('index.html')).toBeInTheDocument()
  expect(filesRequests).toBe(2)
})

test('删除站点必须确认，确认后调用删除接口', async () => {
  let deleted = false
  vi.stubGlobal(
    'fetch',
    vi.fn(async (path: string, init?: RequestInit) => {
      if (init?.method === 'DELETE') {
        deleted = true
        return new Response(null, { status: 204 })
      }
      return new Response(
        JSON.stringify(
          path.endsWith('/releases')
            ? []
            : {
                id: 1,
                slug: 'demo',
                name: '演示',
                description: '',
                is_active: true,
                entry_file: 'index.html',
                not_found_mode: '404',
              },
        ),
      )
    }),
  )
  mount(<SiteDetailPage />, '/sites/demo')
  const user = userEvent.setup()
  await user.click(await screen.findByRole('tab', { name: '设置' }))
  await user.click(screen.getByRole('button', { name: '删除站点' }))
  expect(deleted).toBe(false)
  await user.click(screen.getByRole('button', { name: '确认删除' }))
  expect(deleted).toBe(true)
})
