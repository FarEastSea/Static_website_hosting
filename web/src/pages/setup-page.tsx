import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { Check, ChevronRight, ShieldCheck, Sparkles, UserRound } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Field, FieldError, Label } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { api, ApiError } from '@/lib/api'

const setupSchema = z.object({
  username: z.string().min(3, '用户名至少 3 位').max(64),
  display_name: z.string().min(1, '请输入显示名称').max(100),
  password: z.string().min(10, '密码至少 10 位'),
})
type SetupValues = z.infer<typeof setupSchema>

export function SetupPage() {
  const [step, setStep] = useState(1)
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const form = useForm<SetupValues>({
    resolver: zodResolver(setupSchema),
    defaultValues: { username: 'admin', display_name: '管理员', password: '' },
  })
  const setup = useMutation({ mutationFn: api.setup, onSuccess: () => setStep(3) })
  function finish() {
    queryClient.setQueryData(['setup'], { required: false })
    navigate('/login')
  }
  return (
    <main className="mx-auto flex min-h-screen max-w-5xl items-center px-5 py-12">
      <div className="grid w-full gap-10 lg:grid-cols-[0.8fr_1.2fr]">
        <section className="flex flex-col justify-center">
          <div className="mb-8 flex items-center gap-3">
            <div className="grid size-10 place-items-center rounded-xl bg-violet-500 text-lg font-bold">
              A
            </div>
            <div>
              <p className="font-semibold">Atlas</p>
              <p className="text-xs text-zinc-500">静态站点控制台</p>
            </div>
          </div>
          <h1 className="text-3xl font-semibold tracking-tight">三步完成初始化</h1>
          <p className="mt-3 max-w-md text-sm leading-6 text-zinc-500">
            创建首位管理员后，即可发布、回滚和治理所有静态站点。数据始终保存在你自己的服务器上。
          </p>
          <ol className="mt-8 space-y-4">
            {['欢迎使用 Atlas', '创建管理员', '准备就绪'].map((label, index) => (
              <li key={label} className="flex items-center gap-3 text-sm">
                <span
                  className={`grid size-7 place-items-center rounded-full border ${step > index + 1 ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-300' : step === index + 1 ? 'border-violet-400 bg-violet-500/15 text-violet-200' : 'border-zinc-800 text-zinc-600'}`}
                >
                  {step > index + 1 ? <Check className="size-3.5" /> : index + 1}
                </span>
                <span className={step === index + 1 ? 'text-zinc-100' : 'text-zinc-500'}>
                  {label}
                </span>
              </li>
            ))}
          </ol>
        </section>
        <Card className="animate-enter border-zinc-700/80 bg-zinc-900/80">
          <CardContent className="p-7 sm:p-9">
            {step === 1 && (
              <div>
                <div className="mb-5 grid size-12 place-items-center rounded-xl bg-violet-500/10 text-violet-300">
                  <Sparkles />
                </div>
                <h2 className="text-xl font-semibold">欢迎使用 Atlas</h2>
                <p className="mt-2 text-sm leading-6 text-zinc-500">
                  Atlas
                  使用版本化发布和原子切换保护线上站点。管理域名与站点域名隔离，上传内容不会和控制台共享执行上下文。
                </p>
                <div className="mt-6 grid gap-3 text-sm text-zinc-400 sm:grid-cols-2">
                  <div className="rounded-lg border border-zinc-800 p-4">
                    <ShieldCheck className="mb-2 size-5 text-emerald-400" />
                    安全上传校验
                  </div>
                  <div className="rounded-lg border border-zinc-800 p-4">
                    <UserRound className="mb-2 size-5 text-violet-400" />
                    服务端会话
                  </div>
                </div>
                <Button className="mt-8 w-full" onClick={() => setStep(2)}>
                  开始设置
                  <ChevronRight />
                </Button>
              </div>
            )}
            {step === 2 && (
              <form
                onSubmit={form.handleSubmit((values) => setup.mutate(values))}
                className="space-y-5"
              >
                <div>
                  <h2 className="text-xl font-semibold">创建首位管理员</h2>
                  <p className="mt-1 text-sm text-zinc-500">
                    之后可在成员页面添加其他管理员或编辑者。
                  </p>
                </div>
                <Field>
                  <Label htmlFor="setup-username">用户名</Label>
                  <Input
                    id="setup-username"
                    autoComplete="username"
                    {...form.register('username')}
                  />
                  <FieldError>{form.formState.errors.username?.message}</FieldError>
                </Field>
                <Field>
                  <Label htmlFor="setup-display">显示名称</Label>
                  <Input id="setup-display" {...form.register('display_name')} />
                  <FieldError>{form.formState.errors.display_name?.message}</FieldError>
                </Field>
                <Field>
                  <Label htmlFor="setup-password">密码</Label>
                  <Input
                    id="setup-password"
                    type="password"
                    autoComplete="new-password"
                    placeholder="至少 10 位"
                    {...form.register('password')}
                  />
                  <FieldError>{form.formState.errors.password?.message}</FieldError>
                </Field>
                {setup.error && (
                  <p role="alert" className="rounded-lg bg-red-500/10 p-3 text-sm text-red-300">
                    {setup.error instanceof ApiError ? setup.error.message : '初始化失败'}
                  </p>
                )}
                <Button className="w-full" disabled={setup.isPending}>
                  {setup.isPending ? '正在创建…' : '创建管理员'}
                  <ChevronRight />
                </Button>
              </form>
            )}
            {step === 3 && (
              <div className="text-center">
                <div className="mx-auto mb-5 grid size-14 place-items-center rounded-full bg-emerald-500/10 text-emerald-300">
                  <Check className="size-7" />
                </div>
                <h2 className="text-xl font-semibold">Atlas 已准备就绪</h2>
                <p className="mt-2 text-sm text-zinc-500">请使用刚创建的管理员账号登录控制台。</p>
                <Button className="mt-8 w-full" onClick={finish}>
                  前往登录
                  <ChevronRight />
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </main>
  )
}
