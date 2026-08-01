import { useQuery } from '@tanstack/react-query'
import { Activity, ArrowUpRight, Database, FileUp, Globe2, HardDrive, Webhook } from 'lucide-react'
import { Link } from 'react-router'

import { ErrorView } from '@/components/error-view'
import { PageHeader } from '@/components/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import { formatBytes, formatDate } from '@/lib/utils'

export function DashboardPage() {
  const dashboard = useQuery({
    queryKey: ['dashboard'],
    queryFn: async () => {
      const [sitesPage, audit] = await Promise.all([
        api.sites('?page_size=100'),
        api.audit('?page_size=8').catch(() => ({ items: [], total: 0, page: 1, page_size: 8 })),
      ])
      const releases = (
        await Promise.all(sitesPage.items.map((site) => api.releases(site.slug)))
      ).flat()
      return { sites: sitesPage.items, audit: audit.items, releases }
    },
  })
  if (dashboard.isLoading) return <DashboardSkeleton />
  if (!dashboard.data)
    return <ErrorView message="无法加载概览数据" retry={() => dashboard.refetch()} />
  const { sites, releases, audit } = dashboard.data
  const totalSize = releases.reduce((sum, release) => sum + release.total_size, 0)
  const now = new Date()
  const trend = Array.from({ length: 7 }, (_, offset) => {
    const day = new Date(now)
    day.setHours(0, 0, 0, 0)
    day.setDate(day.getDate() - (6 - offset))
    const next = new Date(day)
    next.setDate(next.getDate() + 1)
    return {
      label: `${day.getMonth() + 1}/${day.getDate()}`,
      value: releases.filter((release) => {
        const value = new Date(release.created_at)
        return value >= day && value < next
      }).length,
    }
  })
  const max = Math.max(1, ...trend.map((item) => item.value))
  const metrics = [
    { label: '站点总数', value: sites.length, icon: Webhook, note: '未包含回收站' },
    {
      label: '在线站点',
      value: sites.filter((site) => site.is_active).length,
      icon: Globe2,
      note: '可公开访问',
    },
    {
      label: '存储占用',
      value: formatBytes(totalSize),
      icon: HardDrive,
      note: `${releases.length} 个版本`,
    },
    {
      label: '近 7 天发布',
      value: trend.reduce((sum, item) => sum + item.value, 0),
      icon: FileUp,
      note: '版本发布次数',
    },
  ]
  return (
    <div className="animate-enter">
      <PageHeader
        title="概览"
        description="站点运行状态、发布趋势与最近活动"
        actions={
          <Button asChild>
            <Link to="/publish">
              <FileUp />
              发布站点
            </Link>
          </Button>
        }
      />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map((metric) => (
          <Card key={metric.label}>
            <CardContent className="p-5">
              <div className="mb-5 flex items-center justify-between">
                <span className="text-xs font-medium text-zinc-500">{metric.label}</span>
                <metric.icon className="size-4 text-zinc-600" />
              </div>
              <p className="text-2xl font-semibold tracking-tight">{metric.value}</p>
              <p className="mt-1 text-xs text-zinc-600">{metric.note}</p>
            </CardContent>
          </Card>
        ))}
      </div>
      <div className="mt-5 grid gap-5 xl:grid-cols-[1.25fr_0.75fr]">
        <Card>
          <CardHeader>
            <CardTitle>近 7 天发布趋势</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex h-56 items-end gap-3" aria-label="近七天发布柱状图">
              {trend.map((item) => (
                <div key={item.label} className="flex flex-1 flex-col items-center gap-2">
                  <span className="text-xs text-zinc-500">{item.value || ''}</span>
                  <div
                    className="w-full rounded-t-md bg-gradient-to-t from-violet-600/45 to-violet-400 transition-all"
                    style={{ height: `${Math.max(4, (item.value / max) * 160)}px` }}
                  />
                  <span className="text-[11px] text-zinc-600">{item.label}</span>
                </div>
              ))}
            </div>
          </CardContent>
        </Card>
        <Card>
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle>最近活动</CardTitle>
            <Button asChild size="sm" variant="ghost">
              <Link to="/audit">
                全部
                <ArrowUpRight />
              </Link>
            </Button>
          </CardHeader>
          <CardContent className="space-y-1">
            {audit.length ? (
              audit.map((item) => (
                <div
                  key={item.id}
                  className="flex gap-3 border-b border-zinc-800/70 py-3 last:border-0"
                >
                  <div className="mt-0.5 grid size-7 shrink-0 place-items-center rounded-lg bg-zinc-800">
                    <Activity className="size-3.5 text-zinc-500" />
                  </div>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-zinc-300">{item.action}</p>
                    <p className="mt-0.5 text-xs text-zinc-600">
                      {item.actor_name} · {formatDate(item.created_at)}
                    </p>
                  </div>
                  <Badge tone={item.result === 'success' ? 'success' : 'danger'}>
                    {item.result}
                  </Badge>
                </div>
              ))
            ) : (
              <div className="grid h-48 place-items-center text-sm text-zinc-600">
                <Database className="mb-2 size-6" />
                暂无活动
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function DashboardSkeleton() {
  return (
    <div>
      <Skeleton className="mb-6 h-12 w-60" />
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {Array.from({ length: 4 }).map((_, index) => (
          <Skeleton key={index} className="h-36" />
        ))}
      </div>
      <div className="mt-5 grid gap-5 xl:grid-cols-2">
        <Skeleton className="h-80" />
        <Skeleton className="h-80" />
      </div>
    </div>
  )
}
