import { useQuery } from '@tanstack/react-query'
import { Activity, ChevronLeft, ChevronRight, Filter, Search } from 'lucide-react'
import { useMemo, useState } from 'react'

import { ErrorView } from '@/components/error-view'
import { PageHeader } from '@/components/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { api } from '@/lib/api'
import type { AuditLog } from '@/lib/types'
import { formatDate } from '@/lib/utils'

export function AuditPage() {
  const [actor, setActor] = useState('')
  const [action, setAction] = useState('')
  const [start, setStart] = useState('')
  const [end, setEnd] = useState('')
  const [page, setPage] = useState(1)
  const [detail, setDetail] = useState<AuditLog | null>(null)
  const query = useMemo(() => {
    const params = new URLSearchParams({ page: String(page), page_size: '20' })
    if (actor) params.set('actor', actor)
    if (action) params.set('action', action)
    if (start) params.set('start', new Date(start).toISOString())
    if (end) params.set('end', new Date(`${end}T23:59:59`).toISOString())
    return `?${params}`
  }, [actor, action, start, end, page])
  const logs = useQuery({ queryKey: ['audit', query], queryFn: () => api.audit(query) })
  const pages = Math.max(1, Math.ceil((logs.data?.total ?? 0) / 20))
  return (
    <div className="animate-enter">
      <PageHeader title="审计日志" description="追踪管理操作、结果、来源地址与请求 ID" />
      <div className="mb-4 grid gap-2 rounded-xl border border-zinc-800 bg-zinc-900/45 p-2 sm:grid-cols-2 lg:grid-cols-4">
        <div className="relative">
          <Search className="absolute left-3 top-2.5 size-4 text-zinc-600" />
          <Input
            aria-label="按操作者筛选"
            className="pl-9"
            placeholder="操作者"
            value={actor}
            onChange={(event) => {
              setActor(event.target.value)
              setPage(1)
            }}
          />
        </div>
        <div className="relative">
          <Filter className="absolute left-3 top-2.5 size-4 text-zinc-600" />
          <Input
            aria-label="按动作筛选"
            className="pl-9"
            placeholder="动作，例如 site.update"
            value={action}
            onChange={(event) => {
              setAction(event.target.value)
              setPage(1)
            }}
          />
        </div>
        <Input
          aria-label="开始日期"
          type="date"
          value={start}
          onChange={(event) => {
            setStart(event.target.value)
            setPage(1)
          }}
        />
        <Input
          aria-label="结束日期"
          type="date"
          value={end}
          onChange={(event) => {
            setEnd(event.target.value)
            setPage(1)
          }}
        />
      </div>
      {logs.isLoading ? (
        <Skeleton className="h-96" />
      ) : logs.error ? (
        <ErrorView message="当前账号可能没有审计权限" retry={() => logs.refetch()} />
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-zinc-900 text-[11px] uppercase text-zinc-600">
                  <tr>
                    <th className="px-4 py-3">时间</th>
                    <th className="px-4 py-3">操作者</th>
                    <th className="px-4 py-3">动作</th>
                    <th className="px-4 py-3">资源</th>
                    <th className="px-4 py-3">结果</th>
                    <th className="px-4 py-3">请求 ID</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800">
                  {logs.data?.items.map((log) => (
                    <tr
                      key={log.id}
                      tabIndex={0}
                      className="cursor-pointer hover:bg-zinc-900/60"
                      onClick={() => setDetail(log)}
                      onKeyDown={(event) => event.key === 'Enter' && setDetail(log)}
                    >
                      <td className="whitespace-nowrap px-4 py-3 text-xs text-zinc-500">
                        {formatDate(log.created_at)}
                      </td>
                      <td className="px-4 py-3 text-zinc-300">{log.actor_name}</td>
                      <td className="px-4 py-3 font-mono text-xs text-violet-300">{log.action}</td>
                      <td className="px-4 py-3 text-xs text-zinc-500">
                        {log.resource_type} {log.resource_id}
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={log.result === 'success' ? 'success' : 'danger'}>
                          {log.result}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 font-mono text-[11px] text-zinc-600">
                        {log.request_id ?? '—'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <div className="flex items-center justify-between border-t border-zinc-800 px-4 py-3 text-xs text-zinc-600">
              <span>
                共 {logs.data?.total ?? 0} 条 · 第 {page}/{pages} 页
              </span>
              <div className="flex gap-1">
                <Button
                  size="icon"
                  variant="ghost"
                  disabled={page <= 1}
                  onClick={() => setPage((value) => value - 1)}
                >
                  <ChevronLeft />
                  <span className="sr-only">上一页</span>
                </Button>
                <Button
                  size="icon"
                  variant="ghost"
                  disabled={page >= pages}
                  onClick={() => setPage((value) => value + 1)}
                >
                  <ChevronRight />
                  <span className="sr-only">下一页</span>
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      )}
      <Dialog open={Boolean(detail)} onOpenChange={(open) => !open && setDetail(null)}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2">
              <Activity className="size-4 text-violet-400" />
              {detail?.action}
            </DialogTitle>
            <DialogDescription>
              {detail && formatDate(detail.created_at)} · {detail?.actor_name}
            </DialogDescription>
          </DialogHeader>
          {detail && (
            <div className="space-y-4">
              <div className="grid gap-3 rounded-lg border border-zinc-800 p-4 text-sm sm:grid-cols-2">
                <Meta
                  label="资源"
                  value={`${detail.resource_type} / ${detail.resource_id ?? '—'}`}
                />
                <Meta label="来源 IP" value={detail.ip_address ?? '—'} />
                <Meta label="请求 ID" value={detail.request_id ?? '—'} />
                <Meta label="结果" value={detail.result} />
              </div>
              <div>
                <p className="mb-2 text-xs font-medium text-zinc-500">详细数据</p>
                <pre className="max-h-72 overflow-auto rounded-lg border border-zinc-800 bg-zinc-950 p-4 text-xs leading-6 text-zinc-400 scrollbar-thin">
                  {JSON.stringify(detail.details_json, null, 2)}
                </pre>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  )
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <p className="text-xs text-zinc-600">{label}</p>
      <p className="mt-1 break-all text-zinc-300">{value}</p>
    </div>
  )
}
