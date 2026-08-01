import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound, Laptop, LogOut, Moon, Palette, ShieldCheck, Sun, UserRound } from 'lucide-react'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { toast } from 'sonner'
import { z } from 'zod'

import { PageHeader } from '@/components/page-header'
import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle } from '@/components/ui/card'
import { Field, FieldError, Label } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { api, ApiError } from '@/lib/api'
import { cn, formatDate } from '@/lib/utils'

const profileSchema = z.object({ display_name: z.string().min(1, '请输入显示名称') })
const passwordSchema = z
  .object({ password: z.string().min(10, '密码至少 10 位'), confirm: z.string() })
  .refine((value) => value.password === value.confirm, {
    path: ['confirm'],
    message: '两次密码不一致',
  })

export function ProfilePage() {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const me = useQuery({ queryKey: ['me'], queryFn: api.me })
  const sessions = useQuery({ queryKey: ['sessions'], queryFn: api.sessions })
  const [theme, setTheme] = useState(() => localStorage.getItem('atlas-theme') ?? 'dark')
  const profileForm = useForm<z.infer<typeof profileSchema>>({
    resolver: zodResolver(profileSchema),
    values: { display_name: me.data?.display_name ?? '' },
  })
  const passwordForm = useForm<z.infer<typeof passwordSchema>>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { password: '', confirm: '' },
  })
  const update = useMutation({
    mutationFn: (display_name: string) => api.updateUser(me.data!.id, { display_name }),
    onSuccess: (value) => {
      queryClient.setQueryData(['me'], value)
      toast.success('个人资料已更新')
    },
    onError: showError,
  })
  const password = useMutation({
    mutationFn: (value: string) => api.changePassword(me.data!.id, value),
    onSuccess: () => {
      queryClient.clear()
      toast.success('密码已修改，请重新登录')
      navigate('/login')
    },
    onError: showError,
  })
  const logoutAll = useMutation({
    mutationFn: api.logoutAll,
    onSuccess: () => {
      queryClient.clear()
      navigate('/login')
    },
  })
  function changeTheme(value: string) {
    setTheme(value)
    localStorage.setItem('atlas-theme', value)
    document.documentElement.classList.toggle('dark', value !== 'light')
    toast.success('主题已切换')
  }
  if (!me.data) return <Skeleton className="h-96" />
  return (
    <div className="animate-enter">
      <PageHeader title="个人设置" description="管理个人资料、安全会话和控制台主题" />
      <div className="grid gap-5 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UserRound className="size-4 text-violet-400" />
              个人资料
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              className="space-y-4"
              onSubmit={profileForm.handleSubmit((values) => update.mutate(values.display_name))}
            >
              <Field>
                <Label>用户名</Label>
                <Input value={me.data.username} disabled />
              </Field>
              <Field>
                <Label htmlFor="profile-name">显示名称</Label>
                <Input id="profile-name" {...profileForm.register('display_name')} />
                <FieldError>{profileForm.formState.errors.display_name?.message}</FieldError>
              </Field>
              <div className="flex items-center justify-between">
                <Badge tone={me.data.role === 'admin' ? 'accent' : 'neutral'}>
                  {me.data.role === 'admin' ? '管理员' : '编辑者'}
                </Badge>
                <Button disabled={update.isPending}>保存资料</Button>
              </div>
            </form>
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <KeyRound className="size-4 text-violet-400" />
              修改密码
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              className="space-y-4"
              onSubmit={passwordForm.handleSubmit((values) => password.mutate(values.password))}
            >
              <Field>
                <Label htmlFor="profile-password">新密码</Label>
                <Input
                  id="profile-password"
                  type="password"
                  autoComplete="new-password"
                  {...passwordForm.register('password')}
                />
                <FieldError>{passwordForm.formState.errors.password?.message}</FieldError>
              </Field>
              <Field>
                <Label htmlFor="profile-confirm">确认新密码</Label>
                <Input
                  id="profile-confirm"
                  type="password"
                  autoComplete="new-password"
                  {...passwordForm.register('confirm')}
                />
                <FieldError>{passwordForm.formState.errors.confirm?.message}</FieldError>
              </Field>
              <Button variant="secondary" disabled={password.isPending}>
                <ShieldCheck />
                更新密码并撤销会话
              </Button>
            </form>
          </CardContent>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader className="flex-row items-center justify-between">
            <CardTitle className="flex items-center gap-2">
              <Laptop className="size-4 text-violet-400" />
              活跃会话
            </CardTitle>
            <Button size="sm" variant="destructive" onClick={() => logoutAll.mutate()}>
              <LogOut />
              登出全部设备
            </Button>
          </CardHeader>
          <CardContent>
            {sessions.isLoading ? (
              <Skeleton className="h-28" />
            ) : (
              <div className="divide-y divide-zinc-800">
                {sessions.data?.map((session) => (
                  <div key={session.id} className="flex items-center gap-4 py-3">
                    <div className="grid size-9 place-items-center rounded-lg bg-zinc-800">
                      <Laptop className="size-4 text-zinc-500" />
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="truncate text-sm text-zinc-300">
                        {session.user_agent ?? '未知设备'}
                      </p>
                      <p className="mt-0.5 text-xs text-zinc-600">
                        {session.ip_address ?? '未知 IP'} · 最近活动{' '}
                        {formatDate(session.last_seen_at)}
                      </p>
                    </div>
                    <Badge tone="success">活跃</Badge>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Palette className="size-4 text-violet-400" />
              控制台主题
            </CardTitle>
          </CardHeader>
          <CardContent className="grid gap-3 sm:grid-cols-2">
            {[
              { value: 'dark', label: '深色', icon: Moon },
              { value: 'light', label: '跟随浅色偏好', icon: Sun },
            ].map((option) => (
              <button
                key={option.value}
                className={cn(
                  'flex items-center gap-3 rounded-xl border p-4 text-left transition',
                  theme === option.value
                    ? 'border-violet-500/50 bg-violet-500/5'
                    : 'border-zinc-800 hover:border-zinc-700',
                )}
                onClick={() => changeTheme(option.value)}
              >
                <option.icon className="size-5 text-zinc-500" />
                <div>
                  <p className="text-sm font-medium">{option.label}</p>
                  <p className="mt-0.5 text-xs text-zinc-600">
                    {option.value === 'dark' ? '降低暗光环境视觉疲劳' : '保留浅色内容偏好'}
                  </p>
                </div>
              </button>
            ))}
          </CardContent>
        </Card>
      </div>
    </div>
  )
}

function showError(error: Error) {
  toast.error(error instanceof ApiError ? error.message : '操作失败')
}
