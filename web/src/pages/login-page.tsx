import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, LockKeyhole, ShieldCheck } from 'lucide-react'
import { useForm } from 'react-hook-form'
import { useLocation, useNavigate } from 'react-router'
import { z } from 'zod'

import { Button } from '@/components/ui/button'
import { Card, CardContent } from '@/components/ui/card'
import { Field, FieldError, Label } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { api, ApiError } from '@/lib/api'

export const loginSchema = z.object({
  username: z.string().min(1, '请输入用户名'),
  password: z.string().min(1, '请输入密码'),
})
type LoginValues = z.infer<typeof loginSchema>

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()
  const form = useForm<LoginValues>({
    resolver: zodResolver(loginSchema),
    defaultValues: { username: '', password: '' },
  })
  const login = useMutation({
    mutationFn: api.login,
    onSuccess: (user) => {
      queryClient.setQueryData(['me'], user)
      const destination = (location.state as { from?: string } | null)?.from ?? '/'
      navigate(destination, { replace: true })
    },
  })
  const error = login.error instanceof ApiError ? login.error : null
  return (
    <main className="grid min-h-screen lg:grid-cols-2">
      <section className="hidden border-r border-zinc-800 bg-zinc-950 p-12 lg:flex lg:flex-col lg:justify-between">
        <div className="flex items-center gap-3">
          <div className="grid size-9 place-items-center rounded-lg bg-violet-500 font-bold">A</div>
          <span className="font-semibold">Atlas</span>
        </div>
        <div className="max-w-lg">
          <p className="mb-4 text-sm font-medium text-violet-300">SELF-HOSTED STATIC DELIVERY</p>
          <h1 className="text-4xl font-semibold leading-tight tracking-tight">
            让每次静态发布
            <br />
            都有清晰的版本边界。
          </h1>
          <p className="mt-5 text-zinc-500">
            版本化存储、即时回滚、完整审计，运行在你自己的基础设施上。
          </p>
        </div>
        <p className="text-xs text-zinc-700">Atlas v2 · Secure by architecture</p>
      </section>
      <section className="flex items-center justify-center px-5 py-12">
        <Card className="w-full max-w-md border-zinc-700/80 bg-zinc-900/75">
          <CardContent className="p-7 sm:p-9">
            <div className="mb-7">
              <div className="mb-5 grid size-11 place-items-center rounded-xl bg-violet-500/10 text-violet-300">
                <LockKeyhole />
              </div>
              <h2 className="text-2xl font-semibold">登录控制台</h2>
              <p className="mt-1 text-sm text-zinc-500">使用 Atlas 管理员或编辑者账号继续</p>
            </div>
            <form
              aria-label="登录表单"
              className="space-y-5"
              onSubmit={form.handleSubmit((values) => login.mutate(values))}
            >
              <Field>
                <Label htmlFor="username">用户名</Label>
                <Input
                  id="username"
                  autoComplete="username"
                  autoFocus
                  placeholder="admin"
                  {...form.register('username')}
                />
                <FieldError>{form.formState.errors.username?.message}</FieldError>
              </Field>
              <Field>
                <Label htmlFor="password">密码</Label>
                <Input
                  id="password"
                  type="password"
                  autoComplete="current-password"
                  {...form.register('password')}
                />
                <FieldError>{form.formState.errors.password?.message}</FieldError>
              </Field>
              {error && (
                <div
                  role="alert"
                  className={`rounded-lg border p-3 text-sm ${error.status === 429 ? 'border-amber-500/20 bg-amber-500/10 text-amber-300' : 'border-red-500/20 bg-red-500/10 text-red-300'}`}
                >
                  {error.message}
                  {error.retryAfter && (
                    <span className="mt-1 block text-xs opacity-70">
                      约 {error.retryAfter} 秒后可重试
                    </span>
                  )}
                </div>
              )}
              <Button className="w-full" disabled={login.isPending}>
                {login.isPending ? '正在验证…' : '登录'}
                <ArrowRight />
              </Button>
            </form>
            <div className="mt-6 flex items-center justify-center gap-2 text-xs text-zinc-600">
              <ShieldCheck className="size-3.5" />
              会话令牌仅存储在 HttpOnly Cookie
            </div>
          </CardContent>
        </Card>
      </section>
    </main>
  )
}
