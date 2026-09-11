import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  Check,
  ChevronRight,
  ExternalLink,
  File,
  FileCode2,
  FileUp,
  Folder,
  GitCommitHorizontal,
  Globe2,
  History,
  LoaderCircle,
  Pause,
  Play,
  RotateCcw,
  Trash2,
} from 'lucide-react'
import { useCallback, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate, useParams } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { ErrorView } from '@/components/error-view'
import { PageHeader } from '@/components/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Field, FieldError, Label } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsContent, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { api, ApiError, uploadRelease } from '@/lib/api'
import type { ManifestFile, ReleaseSummary, Site } from '@/lib/types'
import { cn, formatBytes, formatDate } from '@/lib/utils'

export function SiteDetailPage() {
  const { slug = '' } = useParams()
  const queryClient = useQueryClient()
  const site = useQuery({ queryKey: ['site', slug], queryFn: () => api.site(slug) })
  const releases = useQuery({ queryKey: ['releases', slug], queryFn: () => api.releases(slug) })
  const toggle = useMutation({
    mutationFn: (is_active: boolean) => api.updateSite(slug, { is_active }),
    onSuccess: (value) => {
      queryClient.setQueryData(['site', slug], value)
      toast.success(value.is_active ? '站点已启用' : '站点已停用')
    },
  })
  if (site.isLoading)
    return (
      <>
        <Skeleton className="mb-6 h-14 w-80" />
        <Skeleton className="h-[480px]" />
      </>
    )
  if (!site.data) return <ErrorView message="站点不存在或加载失败" retry={() => site.refetch()} />
  return (
    <div className="animate-enter">
      <PageHeader
        title={site.data.name}
        description={`${site.data.slug} · ${site.data.description || '暂无说明'}`}
        actions={
          <>
            <Button variant="outline" asChild>
              <a href={`/sites/${slug}/`} target="_blank" rel="noreferrer">
                <ExternalLink />
                访问站点
              </a>
            </Button>
            <Button variant="secondary" onClick={() => toggle.mutate(!site.data.is_active)}>
              {site.data.is_active ? <Pause /> : <Play />}
              {site.data.is_active ? '停用' : '启用'}
            </Button>
          </>
        }
      />
      <Tabs defaultValue="overview">
        <TabsList className="w-full justify-start overflow-x-auto">
          <TabsTrigger value="overview">概览</TabsTrigger>
          <TabsTrigger value="releases">版本时间线</TabsTrigger>
          <TabsTrigger value="settings">设置</TabsTrigger>
          <TabsTrigger value="publish">发布</TabsTrigger>
        </TabsList>
        <TabsContent value="overview">
          <Overview site={site.data} releases={releases.data ?? []} />
        </TabsContent>
        <TabsContent value="releases">
          <ReleaseTimeline
            site={site.data}
            releases={releases.data ?? []}
            loading={releases.isLoading}
          />
        </TabsContent>
        <TabsContent value="settings">
          <SiteSettings site={site.data} />
        </TabsContent>
        <TabsContent value="publish">
          <PublishPanel site={site.data} />
        </TabsContent>
      </Tabs>
    </div>
  )
}

function Overview({ site, releases }: { site: Site; releases: ReleaseSummary[] }) {
  const active = releases.find((release) => release.id === site.active_release_id)
  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle>站点状态</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 sm:grid-cols-2">
          <Info
            icon={Globe2}
            label="运行状态"
            value={site.is_active ? '在线' : '已停用'}
            tone={site.is_active ? 'success' : 'neutral'}
          />
          <Info
            icon={GitCommitHorizontal}
            label="在线版本"
            value={active ? `v${active.version}` : '尚未发布'}
          />
          <Info icon={FileCode2} label="入口文件" value={site.entry_file} />
          <Info
            icon={RotateCcw}
            label="404 策略"
            value={site.not_found_mode === 'spa' ? 'SPA 回退' : '标准 404'}
          />
        </CardContent>
      </Card>
      <Card>
        <CardHeader>
          <CardTitle>当前版本</CardTitle>
        </CardHeader>
        <CardContent>
          {active ? (
            <div>
              <p className="text-3xl font-semibold">v{active.version}</p>
              <p className="mt-2 text-sm text-zinc-500">
                {active.file_count} 个文件 · {formatBytes(active.total_size)}
              </p>
              <p className="mt-1 text-xs text-zinc-600">{formatDate(active.created_at)}</p>
              <div className="mt-5 border-t border-zinc-800 pt-4">
                <p className="truncate font-mono text-[11px] text-zinc-600" title={active.checksum}>
                  {active.checksum}
                </p>
              </div>
            </div>
          ) : (
            <p className="text-sm text-zinc-500">切换到“发布”标签上传首个版本。</p>
          )}
        </CardContent>
      </Card>
      <Card className="lg:col-span-3">
        <CardHeader>
          <CardTitle>访问地址</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-2">
          <code className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-xs text-violet-300">
            /sites/{site.slug}/
          </code>
          <code className="rounded-lg border border-zinc-800 bg-zinc-950 p-3 text-xs text-violet-300">
            /api/runtime/{site.slug}.json
          </code>
        </CardContent>
      </Card>
    </div>
  )
}

function Info({
  icon: Icon,
  label,
  value,
  tone,
}: {
  icon: typeof Globe2
  label: string
  value: string
  tone?: 'success' | 'neutral'
}) {
  return (
    <div className="flex items-center gap-3 rounded-lg border border-zinc-800 p-4">
      <div className="grid size-9 place-items-center rounded-lg bg-zinc-800 text-zinc-500">
        <Icon className="size-4" />
      </div>
      <div>
        <p className="text-xs text-zinc-600">{label}</p>
        {tone ? (
          <Badge className="mt-1" tone={tone}>
            {value}
          </Badge>
        ) : (
          <p className="mt-0.5 text-sm text-zinc-300">{value}</p>
        )}
      </div>
    </div>
  )
}

function ReleaseTimeline({
  site,
  releases,
  loading,
}: {
  site: Site
  releases: ReleaseSummary[]
  loading: boolean
}) {
  const queryClient = useQueryClient()
  const [manifest, setManifest] = useState<ReleaseSummary | null>(null)
  const files = useQuery({
    queryKey: ['release-files', manifest?.id],
    queryFn: () => api.releaseFiles(manifest!.id),
    enabled: manifest !== null,
  })
  const activate = useMutation({
    mutationFn: api.activateRelease,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['site', site.slug] })
      queryClient.invalidateQueries({ queryKey: ['releases', site.slug] })
      toast.success('已切换在线版本')
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : '激活失败'),
  })
  const remove = useMutation({
    mutationFn: api.deleteRelease,
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['releases', site.slug] })
      toast.success('旧版本已删除')
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : '删除失败'),
  })
  if (loading) return <Skeleton className="h-96" />
  return (
    <Card>
      <CardContent className="p-5 sm:p-6">
        {releases.map((release, index) => {
          const active = site.active_release_id === release.id
          return (
            <div key={release.id} className="relative flex gap-4 pb-7 last:pb-0">
              {index < releases.length - 1 && (
                <div className="absolute bottom-0 left-[15px] top-8 w-px bg-zinc-800" />
              )}
              <div
                className={cn(
                  'z-10 grid size-8 shrink-0 place-items-center rounded-full border bg-zinc-950',
                  active ? 'border-violet-400 text-violet-300' : 'border-zinc-700 text-zinc-600',
                )}
              >
                {active ? <Check className="size-4" /> : <History className="size-3.5" />}
              </div>
              <div className="min-w-0 flex-1 rounded-lg border border-zinc-800 bg-zinc-900/40 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold">版本 {release.version}</span>
                  {active && <Badge tone="accent">当前在线</Badge>}
                  <span className="ml-auto text-xs text-zinc-600">
                    {formatDate(release.created_at)}
                  </span>
                </div>
                <p className="mt-1 text-sm text-zinc-500">{release.description || '无发布说明'}</p>
                <div className="mt-3 flex flex-wrap items-center gap-3 text-xs text-zinc-600">
                  <span>{release.file_count} 个文件</span>
                  <span>{formatBytes(release.total_size)}</span>
                  <button
                    className="text-violet-400 hover:text-violet-300"
                    onClick={() => setManifest(release)}
                  >
                    查看 manifest
                  </button>
                </div>
                <div className="mt-4 flex gap-2">
                  {!active && (
                    <Button size="sm" variant="outline" onClick={() => activate.mutate(release.id)}>
                      <RotateCcw />
                      激活回滚
                    </Button>
                  )}
                  {!active && (
                    <Button
                      size="sm"
                      variant="destructive"
                      onClick={() => remove.mutate(release.id)}
                    >
                      <Trash2 />
                      删除
                    </Button>
                  )}
                </div>
              </div>
            </div>
          )
        })}
      </CardContent>
      <Dialog open={Boolean(manifest)} onOpenChange={(open) => !open && setManifest(null)}>
        <DialogContent className="max-w-2xl">
          <DialogHeader>
            <DialogTitle>版本 {manifest?.version} 文件树</DialogTitle>
            <DialogDescription>
              {manifest?.file_count} 个文件 · 校验和 {manifest?.checksum.slice(0, 12)}…
            </DialogDescription>
          </DialogHeader>
          <div className="max-h-[55vh] overflow-auto rounded-lg border border-zinc-800 bg-zinc-950 p-2 scrollbar-thin">
            {files.isLoading && <p role="status">正在加载文件清单…</p>}
            {files.isError && (
              <ErrorView message="文件清单加载失败" retry={() => files.refetch()} />
            )}
            {files.data?.files.map((file) => (
              <ManifestRow key={file.path} file={file} />
            ))}
          </div>
        </DialogContent>
      </Dialog>
    </Card>
  )
}

function ManifestRow({ file }: { file: ManifestFile }) {
  const parts = file.path.split('/')
  return (
    <div
      className="flex items-center gap-2 rounded px-2 py-1.5 text-xs hover:bg-zinc-900"
      style={{ paddingLeft: `${(parts.length - 1) * 14 + 8}px` }}
    >
      {parts.length > 1 ? (
        <Folder className="size-3.5 text-amber-500/70" />
      ) : (
        <File className="size-3.5 text-zinc-600" />
      )}
      <span className="min-w-0 flex-1 truncate font-mono text-zinc-400">{parts.at(-1)}</span>
      <span className="text-zinc-700">{formatBytes(file.size)}</span>
    </div>
  )
}

const siteSchema = z.object({
  name: z.string().min(1, '请输入站点名称'),
  description: z.string(),
  entry_file: z.string().min(1, '请输入入口文件'),
  not_found_mode: z.enum(['404', 'spa']),
})
type SiteValues = z.infer<typeof siteSchema>

function SiteSettings({ site }: { site: Site }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const [deleteOpen, setDeleteOpen] = useState(false)
  const form = useForm<SiteValues>({
    resolver: zodResolver(siteSchema),
    values: {
      name: site.name,
      description: site.description,
      entry_file: site.entry_file,
      not_found_mode: site.not_found_mode,
    },
  })
  const update = useMutation({
    mutationFn: (values: SiteValues) => api.updateSite(site.slug, values),
    onSuccess: (value) => {
      queryClient.setQueryData(['site', site.slug], value)
      toast.success('站点设置已保存')
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : '保存失败'),
  })
  const remove = useMutation({
    mutationFn: () => api.deleteSite(site.slug),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['sites'] })
      toast.success('站点已移入回收站')
      navigate('/sites')
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : '删除失败'),
  })
  return (
    <div className="grid gap-5 lg:grid-cols-[1fr_360px]">
      <Card>
        <CardHeader>
          <CardTitle>基本设置</CardTitle>
        </CardHeader>
        <CardContent>
          <form
            className="space-y-5"
            onSubmit={form.handleSubmit((values) => update.mutate(values))}
          >
            <Field>
              <Label htmlFor="site-name">站点名称</Label>
              <Input id="site-name" {...form.register('name')} />
              <FieldError>{form.formState.errors.name?.message}</FieldError>
            </Field>
            <Field>
              <Label htmlFor="site-description">站点说明</Label>
              <Input id="site-description" {...form.register('description')} />
            </Field>
            <Field>
              <Label htmlFor="entry-file">入口文件</Label>
              <Input id="entry-file" className="font-mono" {...form.register('entry_file')} />
              <FieldError>{form.formState.errors.entry_file?.message}</FieldError>
            </Field>
            <Field>
              <Label htmlFor="not-found">未找到页面策略</Label>
              <select
                id="not-found"
                className="h-9 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 text-sm"
                {...form.register('not_found_mode')}
              >
                <option value="404">返回标准 404</option>
                <option value="spa">回退到入口文件（SPA）</option>
              </select>
            </Field>
            <Button disabled={update.isPending}>{update.isPending ? '保存中…' : '保存设置'}</Button>
          </form>
        </CardContent>
      </Card>
      <Card className="border-red-500/20">
        <CardHeader>
          <CardTitle className="text-red-300">危险操作</CardTitle>
        </CardHeader>
        <CardContent>
          <p className="text-sm leading-6 text-zinc-500">
            删除后站点会进入回收站，并在保留期结束后自动清理。
          </p>
          <Button className="mt-5" variant="destructive" onClick={() => setDeleteOpen(true)}>
            <Trash2 />
            删除站点
          </Button>
        </CardContent>
      </Card>
      <Dialog open={deleteOpen} onOpenChange={setDeleteOpen}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>确认删除 {site.name}？</DialogTitle>
            <DialogDescription>站点将立即下线并移动到回收站，可以在到期前恢复。</DialogDescription>
          </DialogHeader>
          <div className="flex justify-end gap-2">
            <Button variant="ghost" onClick={() => setDeleteOpen(false)}>
              取消
            </Button>
            <Button
              variant="destructive"
              onClick={() => remove.mutate()}
              disabled={remove.isPending}
            >
              确认删除
            </Button>
          </div>
        </DialogContent>
      </Dialog>
    </div>
  )
}

function PublishPanel({ site }: { site: Site }) {
  const [file, setFile] = useState<File | null>(null)
  const [description, setDescription] = useState('')
  const [progress, setProgress] = useState(0)
  const [uploading, setUploading] = useState(false)
  const [dragging, setDragging] = useState(false)
  const queryClient = useQueryClient()
  const accept = useCallback((candidate?: File) => {
    if (!candidate) return
    if (!/\.(zip|html?|HTML?)$/.test(candidate.name)) {
      toast.error('只支持 ZIP、HTML 或 HTM 文件')
      return
    }
    setFile(candidate)
  }, [])
  async function publish() {
    if (!file) return
    setUploading(true)
    setProgress(0)
    try {
      const release = await uploadRelease(site.slug, file, description, setProgress)
      toast.success(`版本 ${release.version} 已发布`)
      setFile(null)
      setDescription('')
      await Promise.all([
        queryClient.invalidateQueries({ queryKey: ['site', site.slug] }),
        queryClient.invalidateQueries({ queryKey: ['releases', site.slug] }),
        queryClient.invalidateQueries({ queryKey: ['dashboard'] }),
      ])
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : '发布失败')
    } finally {
      setUploading(false)
    }
  }
  return (
    <Card>
      <CardHeader>
        <CardTitle>发布新版本</CardTitle>
      </CardHeader>
      <CardContent className="space-y-5">
        <div
          className={cn(
            'flex min-h-60 flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 text-center transition',
            dragging ? 'border-violet-400 bg-violet-500/5' : 'border-zinc-800 bg-zinc-950/35',
          )}
          onDragEnter={(event) => {
            event.preventDefault()
            setDragging(true)
          }}
          onDragOver={(event) => event.preventDefault()}
          onDragLeave={() => setDragging(false)}
          onDrop={(event) => {
            event.preventDefault()
            setDragging(false)
            accept(event.dataTransfer.files[0])
          }}
        >
          <div className="mb-4 grid size-12 place-items-center rounded-xl bg-zinc-800 text-zinc-400">
            <FileUp />
          </div>
          {file ? (
            <>
              <p className="font-medium text-zinc-200">{file.name}</p>
              <p className="mt-1 text-xs text-zinc-600">{formatBytes(file.size)}</p>
              <Button className="mt-4" size="sm" variant="ghost" onClick={() => setFile(null)}>
                重新选择
              </Button>
            </>
          ) : (
            <>
              <p className="font-medium text-zinc-300">拖拽 ZIP 或 HTML 到这里</p>
              <p className="mt-1 text-sm text-zinc-600">
                ZIP 根目录或唯一顶层目录需包含 index.html
              </p>
              <label className="mt-4 inline-flex h-9 cursor-pointer items-center rounded-lg border border-zinc-700 px-3 text-sm hover:bg-zinc-800">
                选择文件
                <input
                  className="sr-only"
                  type="file"
                  accept=".zip,.html,.htm"
                  onChange={(event) => accept(event.target.files?.[0])}
                />
              </label>
            </>
          )}
        </div>
        <Field>
          <Label htmlFor="release-description">发布说明</Label>
          <Input
            id="release-description"
            placeholder="这次发布包含了什么？"
            value={description}
            onChange={(event) => setDescription(event.target.value)}
          />
        </Field>
        {uploading && (
          <div>
            <div className="mb-2 flex justify-between text-xs text-zinc-500">
              <span className="flex items-center gap-2">
                <LoaderCircle className="size-3 animate-spin" />
                正在上传并校验
              </span>
              <span>{progress}%</span>
            </div>
            <div className="h-2 overflow-hidden rounded-full bg-zinc-800">
              <div
                className="h-full rounded-full bg-violet-500 transition-all"
                style={{ width: `${progress}%` }}
              />
            </div>
          </div>
        )}
        <Button onClick={publish} disabled={!file || uploading}>
          {uploading ? '发布中…' : '发布并激活'}
          <ChevronRight />
        </Button>
      </CardContent>
    </Card>
  )
}
