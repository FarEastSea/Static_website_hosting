import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, expect, test, vi } from 'vitest'
import { SitesPage } from '@/pages/sites-page'
import { PublishPage } from '@/pages/publish-page'
import { RecyclePage } from '@/pages/recycle-page'

const site = {
  id: 1,
  slug: 'demo',
  name: '演示',
  is_active: true,
  created_at: '2026-09-12T00:00:00Z',
  updated_at: '2026-09-12T00:00:00Z',
}
afterEach(() => {
  vi.unstubAllGlobals()
  localStorage.clear()
})
function mount(page: React.ReactNode) {
  return render(
    <QueryClientProvider
      client={
        new QueryClient({
          defaultOptions: { queries: { retry: false }, mutations: { retry: false } },
        })
      }
    >
      <MemoryRouter>{page}</MemoryRouter>
    </QueryClientProvider>,
  )
}

test('站点筛选发送条件，启停失败恢复原状态', async () => {
  let rejectToggle: (value: Response) => void = () => {}
  const fetcher = vi.fn((_url: string, init?: RequestInit) =>
    init?.method === 'PATCH'
      ? new Promise<Response>((resolve) => {
          rejectToggle = resolve
        })
      : Promise.resolve(new Response(JSON.stringify({ items: [site], total: 1 }))),
  )
  vi.stubGlobal('fetch', fetcher)
  mount(<SitesPage />)
  const user = userEvent.setup()
  await user.click(await screen.findByRole('button', { name: '停用' }))
  expect(await screen.findByRole('button', { name: '启用' })).toBeInTheDocument()
  await act(async () => rejectToggle(new Response('{}', { status: 500 })))
  expect(await screen.findByRole('button', { name: '停用' })).toBeInTheDocument()
  await user.selectOptions(screen.getByLabelText('状态筛选'), 'active')
  await waitFor(() =>
    expect(fetcher.mock.calls.some(([url]) => url.includes('status=active'))).toBe(true),
  )
})

test('发布向导创建站点、显示上传进度并完成', async () => {
  class Upload {
    static current: Upload
    upload: {
      onprogress?: (event: { lengthComputable: boolean; loaded: number; total: number }) => void
    } = {}
    onload?: () => void
    withCredentials = false
    status = 201
    responseText = JSON.stringify({ id: 1 })
    open() {
      Upload.current = this
    }
    send() {}
  }
  vi.stubGlobal('XMLHttpRequest', Upload)
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response(JSON.stringify(site))))
  mount(<PublishPage />)
  const user = userEvent.setup()
  await user.type(screen.getByLabelText('站点名称'), '演示')
  await user.type(screen.getByLabelText('Slug'), 'demo')
  await user.click(screen.getByRole('button', { name: '创建并继续' }))
  await user.upload(
    await screen.findByLabelText(/点击选择发布文件/),
    new File(['hello'], 'index.html', { type: 'text/html' }),
  )
  await user.click(screen.getByRole('button', { name: '发布并激活' }))
  act(() => Upload.current.upload.onprogress?.({ lengthComputable: true, loaded: 50, total: 100 }))
  expect(await screen.findByText('50%')).toBeInTheDocument()
  act(() => Upload.current.onload?.())
  expect(await screen.findByText('站点发布成功')).toBeInTheDocument()
})

test('回收站恢复后重新加载列表', async () => {
  let restored = false
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url.endsWith('/restore')) {
        restored = true
        return new Response(JSON.stringify(site))
      }
      return new Response(
        JSON.stringify(
          restored
            ? []
            : [
                {
                  id: 1,
                  slug: 'demo',
                  kind: 'site',
                  size_bytes: 10,
                  deleted_at: '2026-09-12T00:00:00Z',
                  purge_after: '2026-09-19T00:00:00Z',
                },
              ],
        ),
      )
    }),
  )
  mount(<RecyclePage />)
  await userEvent.click(await screen.findByRole('button', { name: '恢复' }))
  expect(await screen.findByText('回收站为空')).toBeInTheDocument()
})
