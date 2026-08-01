import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, ChevronRight, FileUp, Globe2, LoaderCircle } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { PageHeader } from '@/components/page-header'
import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Field, FieldError, Label } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { api, ApiError, uploadRelease } from '@/lib/api'
import type { Site } from '@/lib/types'
import { cn, formatBytes } from '@/lib/utils'

const schema = z.object({
  slug: z.string().regex(/^[a-z0-9][a-z0-9-]{1,62}[a-z0-9]$/, '使用 3-64 位小写字母、数字或连字符'),
  name: z.string().min(1, '请输入站点名称'),
  description: z.string(),
  not_found_mode: z.enum(['404', 'spa']),
})
type Values = z.infer<typeof schema>

export function PublishPage() {
  const [step, setStep] = useState(1)
  const [site, setSite] = useState<Site | null>(null)
  const [file, setFile] = useState<File | null>(null)
  const [progress, setProgress] = useState(0)
  const [uploading, setUploading] = useState(false)
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { slug: '', name: '', description: '', not_found_mode: '404' },
  })
  const create = useMutation({
    mutationFn: api.createSite,
    onSuccess: (value) => {
      setSite(value)
      setStep(2)
      queryClient.invalidateQueries({ queryKey: ['sites'] })
    },
    onError: (error) => toast.error(error instanceof ApiError ? error.message : '创建失败'),
  })
  async function publish() {
    if (!site || !file) return
    setUploading(true)
    try {
      await uploadRelease(site.slug, file, '首次发布', setProgress)
      setStep(3)
      queryClient.invalidateQueries({ queryKey: ['dashboard'] })
    } catch (error) {
      toast.error(error instanceof ApiError ? error.message : '发布失败')
    } finally {
      setUploading(false)
    }
  }
  return (
    <div className="mx-auto max-w-3xl animate-enter">
      <PageHeader title="发布新站点" description="创建站点、上传内容并激活首个版本" />
      <div className="mb-6 flex items-center">
        {['站点信息', '上传内容', '完成'].map((label, index) => (
          <div key={label} className="flex flex-1 items-center last:flex-none">
            <div className="flex items-center gap-2">
              <span
                className={cn(
                  'grid size-7 place-items-center rounded-full border text-xs',
                  step > index + 1
                    ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300'
                    : step === index + 1
                      ? 'border-violet-400 bg-violet-500/10 text-violet-300'
                      : 'border-zinc-800 text-zinc-600',
                )}
              >
                {step > index + 1 ? <Check className="size-3.5" /> : index + 1}
              </span>
              <span className="hidden text-xs text-zinc-500 sm:block">{label}</span>
            </div>
            {index < 2 && <div className="mx-3 h-px flex-1 bg-zinc-800" />}
          </div>
        ))}
      </div>
      <Card>
        <CardContent className="p-6 sm:p-8">
          {step === 1 && (
            <form
              className="space-y-5"
              onSubmit={form.handleSubmit((values) => create.mutate(values))}
            >
              <div className="mb-6">
                <div className="mb-4 grid size-11 place-items-center rounded-xl bg-violet-500/10 text-violet-300">
                  <Globe2 />
                </div>
                <h2 className="text-lg font-semibold">定义站点</h2>
                <p className="mt-1 text-sm text-zinc-500">
                  slug 创建后不可修改，并会成为公开 URL 的一部分。
                </p>
              </div>
              <div className="grid gap-5 sm:grid-cols-2">
                <Field>
                  <Label htmlFor="publish-name">站点名称</Label>
                  <Input id="publish-name" {...form.register('name')} />
                  <FieldError>{form.formState.errors.name?.message}</FieldError>
                </Field>
                <Field>
                  <Label htmlFor="publish-slug">Slug</Label>
                  <Input
                    id="publish-slug"
                    className="font-mono"
                    placeholder="my-site"
                    {...form.register('slug')}
                  />
                  <FieldError>{form.formState.errors.slug?.message}</FieldError>
                </Field>
              </div>
              <Field>
                <Label htmlFor="publish-description">站点说明</Label>
                <Input id="publish-description" {...form.register('description')} />
              </Field>
              <Field>
                <Label htmlFor="publish-mode">路由模式</Label>
                <select
                  id="publish-mode"
                  className="h-9 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 text-sm"
                  {...form.register('not_found_mode')}
                >
                  <option value="404">多页站点（标准 404）</option>
                  <option value="spa">单页应用（回退 index.html）</option>
                </select>
              </Field>
              <div className="flex justify-end">
                <Button disabled={create.isPending}>
                  创建并继续
                  <ChevronRight />
                </Button>
              </div>
            </form>
          )}
          {step === 2 && (
            <div>
              <div className="mb-6">
                <div className="mb-4 grid size-11 place-items-center rounded-xl bg-violet-500/10 text-violet-300">
                  <FileUp />
                </div>
                <h2 className="text-lg font-semibold">上传首个版本</h2>
                <p className="mt-1 text-sm text-zinc-500">
                  站点 {site?.slug} 已创建。选择 HTML 或 ZIP 发布。
                </p>
              </div>
              <label className="flex min-h-56 cursor-pointer flex-col items-center justify-center rounded-xl border-2 border-dashed border-zinc-800 bg-zinc-950/30 text-center hover:border-zinc-700">
                <FileUp className="mb-4 size-8 text-zinc-600" />
                {file ? (
                  <>
                    <span className="text-sm font-medium text-zinc-300">{file.name}</span>
                    <span className="mt-1 text-xs text-zinc-600">{formatBytes(file.size)}</span>
                  </>
                ) : (
                  <>
                    <span className="text-sm text-zinc-400">点击选择发布文件</span>
                    <span className="mt-1 text-xs text-zinc-600">.zip / .html / .htm</span>
                  </>
                )}
                <input
                  className="sr-only"
                  type="file"
                  accept=".zip,.html,.htm"
                  onChange={(event) => setFile(event.target.files?.[0] ?? null)}
                />
              </label>
              {uploading && (
                <div className="mt-5">
                  <div className="mb-2 flex justify-between text-xs text-zinc-500">
                    <span className="flex items-center gap-2">
                      <LoaderCircle className="size-3 animate-spin" />
                      上传中
                    </span>
                    <span>{progress}%</span>
                  </div>
                  <div className="h-2 rounded-full bg-zinc-800">
                    <div
                      className="h-2 rounded-full bg-violet-500"
                      style={{ width: `${progress}%` }}
                    />
                  </div>
                </div>
              )}
              <div className="mt-6 flex justify-end">
                <Button disabled={!file || uploading} onClick={publish}>
                  发布并激活
                  <ChevronRight />
                </Button>
              </div>
            </div>
          )}
          {step === 3 && (
            <div className="py-8 text-center">
              <div className="mx-auto mb-5 grid size-14 place-items-center rounded-full bg-emerald-500/10 text-emerald-300">
                <Check className="size-7" />
              </div>
              <h2 className="text-xl font-semibold">站点发布成功</h2>
              <p className="mt-2 text-sm text-zinc-500">{site?.name} 的首个版本已经在线。</p>
              <div className="mt-7 flex justify-center gap-2">
                <Button variant="outline" asChild>
                  <a href={`/sites/${site?.slug}/`} target="_blank" rel="noreferrer">
                    访问站点
                  </a>
                </Button>
                <Button onClick={() => navigate(`/sites/${site?.slug}`)}>
                  查看详情
                  <ChevronRight />
                </Button>
              </div>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  )
}
