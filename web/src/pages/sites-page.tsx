import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  CheckSquare,
  FileUp,
  Grid2X2,
  List,
  MoreHorizontal,
  Pause,
  Play,
  Search,
  Webhook,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { ErrorView } from '@/components/error-view'
import { PageHeader } from '@/components/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { EmptyState } from '@/components/ui/empty-state'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { api, ApiError } from '@/lib/api'
import type { Page, Site } from '@/lib/types'
import { cn, formatDate } from '@/lib/utils'

export function SitesPage() {
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState('all')
  const [sort, setSort] = useState('updated_at')
  const [view, setView] = useState<'table' | 'cards'>(
    () => (localStorage.getItem('atlas-site-view') as 'table' | 'cards') || 'table',
  )
  const [selected, setSelected] = useState<number[]>([])
  const queryClient = useQueryClient()
  const query = useMemo(
    () => `?page_size=100&q=${encodeURIComponent(search)}&status=${status}&sort=${sort}`,
    [search, status, sort],
  )
  const sites = useQuery({ queryKey: ['sites', query], queryFn: () => api.sites(query) })
  const toggle = useMutation({
    mutationFn: ({ slug, is_active }: { slug: string; is_active: boolean }) =>
      api.updateSite(slug, { is_active }),
    onMutate: async ({ slug, is_active }) => {
      await queryClient.cancelQueries({ queryKey: ['sites'] })
      const previous = queryClient.getQueryData<Page<Site>>(['sites', query])
      queryClient.setQueryData<Page<Site>>(['sites', query], (old) =>
        old
          ? {
              ...old,
              items: old.items.map((site) => (site.slug === slug ? { ...site, is_active } : site)),
            }
          : old,
      )
      return { previous }
    },
    onError: (error, _variables, context) => {
      if (context?.previous) queryClient.setQueryData(['sites', query], context.previous)
      toast.error(error instanceof ApiError ? error.message : '更新失败')
    },
    onSuccess: () => toast.success('站点状态已更新'),
    onSettled: () => queryClient.invalidateQueries({ queryKey: ['sites'] }),
  })
  async function bulk(active: boolean) {
    const targets = sites.data?.items.filter((site) => selected.includes(site.id)) ?? []
    await Promise.all(
      targets.map((site) => toggle.mutateAsync({ slug: site.slug, is_active: active })),
    )
    setSelected([])
  }
  function changeView(value: 'table' | 'cards') {
    setView(value)
    localStorage.setItem('atlas-site-view', value)
  }
  return (
    <div className="animate-enter">
      <PageHeader
        title="站点"
        description="管理发布状态、版本与站点配置"
        actions={
          <Button asChild>
            <Link to="/publish">
              <FileUp />
              发布站点
            </Link>
          </Button>
        }
      />
      <div className="mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900/45 p-2">
        <div className="relative min-w-52 flex-1">
          <Search className="absolute left-3 top-2.5 size-4 text-zinc-600" />
          <Input
            aria-label="搜索站点"
            className="border-0 bg-transparent pl-9 shadow-none"
            placeholder="搜索名称或 slug"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
        </div>
        <select
          aria-label="状态筛选"
          className="h-9 rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-sm text-zinc-300"
          value={status}
          onChange={(event) => setStatus(event.target.value)}
        >
          <option value="all">全部状态</option>
          <option value="active">在线</option>
          <option value="inactive">已停用</option>
        </select>
        <select
          aria-label="排序"
          className="h-9 rounded-lg border border-zinc-700 bg-zinc-900 px-3 text-sm text-zinc-300"
          value={sort}
          onChange={(event) => setSort(event.target.value)}
        >
          <option value="updated_at">最近更新</option>
          <option value="name">名称</option>
        </select>
        <div className="flex rounded-lg border border-zinc-700 p-0.5">
          <button
            aria-label="表格视图"
            className={cn(
              'rounded-md p-1.5 text-zinc-600',
              view === 'table' && 'bg-zinc-700 text-zinc-200',
            )}
            onClick={() => changeView('table')}
          >
            <List className="size-4" />
          </button>
          <button
            aria-label="卡片视图"
            className={cn(
              'rounded-md p-1.5 text-zinc-600',
              view === 'cards' && 'bg-zinc-700 text-zinc-200',
            )}
            onClick={() => changeView('cards')}
          >
            <Grid2X2 className="size-4" />
          </button>
        </div>
      </div>
      {selected.length > 0 && (
        <div className="mb-3 flex items-center gap-2 rounded-lg border border-violet-500/20 bg-violet-500/5 px-3 py-2 text-sm">
          <CheckSquare className="size-4 text-violet-400" />
          <span className="mr-auto text-zinc-400">已选择 {selected.length} 个站点</span>
          <Button size="sm" variant="ghost" onClick={() => bulk(true)}>
            <Play />
            批量启用
          </Button>
          <Button size="sm" variant="ghost" onClick={() => bulk(false)}>
            <Pause />
            批量停用
          </Button>
        </div>
      )}
      {sites.isLoading ? (
        <SitesSkeleton view={view} />
      ) : sites.error ? (
        <ErrorView message="无法加载站点" retry={() => sites.refetch()} />
      ) : !sites.data?.items.length ? (
        <EmptyState
          icon={Webhook}
          title="还没有站点"
          description="创建站点并发布首个 HTML 或 ZIP 版本。"
          action={
            <Button asChild>
              <Link to="/publish">发布第一个站点</Link>
            </Button>
          }
        />
      ) : view === 'table' ? (
        <SiteTable
          sites={sites.data.items}
          selected={selected}
          setSelected={setSelected}
          toggle={(site) => toggle.mutate({ slug: site.slug, is_active: !site.is_active })}
        />
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {sites.data.items.map((site) => (
            <SiteCard
              key={site.id}
              site={site}
              selected={selected.includes(site.id)}
              select={() =>
                setSelected((old) =>
                  old.includes(site.id) ? old.filter((id) => id !== site.id) : [...old, site.id],
                )
              }
              toggle={() => toggle.mutate({ slug: site.slug, is_active: !site.is_active })}
            />
          ))}
        </div>
      )}
    </div>
  )
}

function SiteTable({
  sites,
  selected,
  setSelected,
  toggle,
}: {
  sites: Site[]
  selected: number[]
  setSelected: (ids: number[]) => void
  toggle: (site: Site) => void
}) {
  return (
    <div className="overflow-hidden rounded-xl border border-zinc-800">
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="bg-zinc-900 text-[11px] uppercase tracking-wide text-zinc-600">
            <tr>
              <th className="w-10 px-3 py-2.5">
                <input
                  aria-label="选择全部站点"
                  type="checkbox"
                  checked={selected.length === sites.length}
                  onChange={(event) =>
                    setSelected(event.target.checked ? sites.map((site) => site.id) : [])
                  }
                />
              </th>
              <th className="px-3 py-2.5">站点</th>
              <th className="px-3 py-2.5">状态</th>
              <th className="px-3 py-2.5">入口</th>
              <th className="px-3 py-2.5">最近更新</th>
              <th className="w-28 px-3 py-2.5 text-right">操作</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-800 bg-zinc-950/25">
            {sites.map((site) => (
              <tr key={site.id} className="hover:bg-zinc-900/60">
                <td className="px-3 py-3">
                  <input
                    aria-label={`选择 ${site.name}`}
                    type="checkbox"
                    checked={selected.includes(site.id)}
                    onChange={(event) =>
                      setSelected(
                        event.target.checked
                          ? [...selected, site.id]
                          : selected.filter((id) => id !== site.id),
                      )
                    }
                  />
                </td>
                <td className="px-3 py-3">
                  <Link
                    to={`/sites/${site.slug}`}
                    className="font-medium text-zinc-200 hover:text-violet-300"
                  >
                    {site.name}
                  </Link>
                  <p className="mt-0.5 font-mono text-[11px] text-zinc-600">{site.slug}</p>
                </td>
                <td className="px-3 py-3">
                  <Badge tone={site.is_active ? 'success' : 'neutral'}>
                    {site.is_active ? '在线' : '停用'}
                  </Badge>
                </td>
                <td className="px-3 py-3 font-mono text-xs text-zinc-500">{site.entry_file}</td>
                <td className="px-3 py-3 text-xs text-zinc-500">{formatDate(site.updated_at)}</td>
                <td className="px-3 py-3 text-right">
                  <Button size="sm" variant="ghost" onClick={() => toggle(site)}>
                    {site.is_active ? <Pause /> : <Play />}
                    {site.is_active ? '停用' : '启用'}
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

function SiteCard({
  site,
  selected,
  select,
  toggle,
}: {
  site: Site
  selected: boolean
  select: () => void
  toggle: () => void
}) {
  return (
    <Card
      className={cn('group transition hover:border-zinc-700', selected && 'border-violet-500/50')}
    >
      <CardContent className="p-5">
        <div className="mb-5 flex items-start justify-between">
          <button
            aria-label={`选择 ${site.name}`}
            onClick={select}
            className={cn(
              'grid size-5 place-items-center rounded border border-zinc-700',
              selected && 'border-violet-500 bg-violet-500',
            )}
          >
            {selected && <CheckSquare className="size-3" />}
          </button>
          <Button variant="ghost" size="icon" onClick={toggle}>
            <MoreHorizontal />
          </Button>
        </div>
        <Link
          to={`/sites/${site.slug}`}
          className="text-base font-medium text-zinc-100 group-hover:text-violet-300"
        >
          {site.name}
        </Link>
        <p className="mt-1 font-mono text-xs text-zinc-600">{site.slug}</p>
        <p className="mt-3 line-clamp-2 min-h-10 text-sm text-zinc-500">
          {site.description || '暂无站点说明'}
        </p>
        <div className="mt-5 flex items-center justify-between border-t border-zinc-800 pt-4">
          <Badge tone={site.is_active ? 'success' : 'neutral'}>
            {site.is_active ? '在线' : '停用'}
          </Badge>
          <span className="text-[11px] text-zinc-600">{formatDate(site.updated_at)}</span>
        </div>
      </CardContent>
    </Card>
  )
}

function SitesSkeleton({ view }: { view: 'table' | 'cards' }) {
  return view === 'table' ? (
    <Skeleton className="h-96" />
  ) : (
    <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
      {Array.from({ length: 6 }).map((_, index) => (
        <Skeleton key={index} className="h-60" />
      ))}
    </div>
  )
}
