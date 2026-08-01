import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Archive, RotateCcw, Trash2 } from 'lucide-react'
import { toast } from 'sonner'

import { ErrorView } from '@/components/error-view'
import { PageHeader } from '@/components/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { EmptyState } from '@/components/ui/empty-state'
import { Skeleton } from '@/components/ui/skeleton'
import { api, ApiError } from '@/lib/api'
import { daysRemaining, formatBytes, formatDate } from '@/lib/utils'

export function RecyclePage() {
  const queryClient = useQueryClient()
  const items = useQuery({ queryKey: ['recycle'], queryFn: api.recycle })
  const restore = useMutation({
    mutationFn: api.restoreRecycle,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['recycle'] })
      queryClient.invalidateQueries({ queryKey: ['sites'] })
      toast.success('站点已恢复')
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : '恢复失败'),
  })
  const purge = useMutation({
    mutationFn: api.purgeRecycle,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['recycle'] })
      toast.success('回收项已永久删除')
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : '清理失败'),
  })
  return (
    <div className="animate-enter">
      <PageHeader title="回收站" description="到期后后台任务将永久清理站点文件" />
      {items.isLoading ? (
        <Skeleton className="h-72" />
      ) : items.error ? (
        <ErrorView message="无法加载回收站" retry={() => items.refetch()} />
      ) : !items.data?.length ? (
        <EmptyState
          icon={Archive}
          title="回收站为空"
          description="删除的站点会在保留期内出现在这里。"
        />
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-zinc-900 text-[11px] uppercase text-zinc-600">
                  <tr>
                    <th className="px-4 py-3">站点</th>
                    <th className="px-4 py-3">类型</th>
                    <th className="px-4 py-3">大小</th>
                    <th className="px-4 py-3">删除时间</th>
                    <th className="px-4 py-3">剩余保留</th>
                    <th className="px-4 py-3 text-right">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800">
                  {items.data.map((item) => (
                    <tr key={item.id} className="hover:bg-zinc-900/50">
                      <td className="px-4 py-3 font-medium text-zinc-300">{item.slug}</td>
                      <td className="px-4 py-3">
                        <Badge tone={item.kind === 'legacy' ? 'warning' : 'neutral'}>
                          {item.kind === 'legacy' ? 'v1 遗留' : '站点'}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 text-xs text-zinc-500">
                        {formatBytes(item.size_bytes)}
                      </td>
                      <td className="px-4 py-3 text-xs text-zinc-500">
                        {formatDate(item.deleted_at)}
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={daysRemaining(item.purge_after) <= 1 ? 'danger' : 'warning'}>
                          {daysRemaining(item.purge_after)} 天
                        </Badge>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1">
                          {item.kind !== 'legacy' && (
                            <Button
                              size="sm"
                              variant="ghost"
                              onClick={() => restore.mutate(item.id)}
                            >
                              <RotateCcw />
                              恢复
                            </Button>
                          )}
                          <Button
                            size="sm"
                            variant="destructive"
                            onClick={() => purge.mutate(item.id)}
                          >
                            <Trash2 />
                            永久删除
                          </Button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  )
}
