import { zodResolver } from '@hookform/resolvers/zod'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { KeyRound, Plus, Shield, Trash2, UserRound, Users } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'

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
import { EmptyState } from '@/components/ui/empty-state'
import { Field, FieldError, Label } from '@/components/ui/field'
import { Input } from '@/components/ui/input'
import { Skeleton } from '@/components/ui/skeleton'
import { api, ApiError } from '@/lib/api'
import type { User } from '@/lib/types'
import { formatDate } from '@/lib/utils'

const userSchema = z.object({
  username: z.string().min(3, '用户名至少 3 位'),
  display_name: z.string().min(1, '请输入显示名称'),
  password: z.string().min(10, '密码至少 10 位'),
  role: z.enum(['admin', 'editor']),
})
const passwordSchema = z
  .object({ password: z.string().min(10, '密码至少 10 位'), confirm: z.string() })
  .refine((value) => value.password === value.confirm, {
    path: ['confirm'],
    message: '两次密码不一致',
  })
type UserValues = z.infer<typeof userSchema>
type PasswordValues = z.infer<typeof passwordSchema>

export function UsersPage() {
  const [createOpen, setCreateOpen] = useState(false)
  const [passwordUser, setPasswordUser] = useState<User | null>(null)
  const queryClient = useQueryClient()
  const users = useQuery({ queryKey: ['users'], queryFn: api.users })
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['users'] })
  const update = useMutation({
    mutationFn: ({ id, body }: { id: number; body: Partial<User> }) => api.updateUser(id, body),
    onSuccess: () => {
      refresh()
      toast.success('成员信息已更新')
    },
    onError: showError,
  })
  const remove = useMutation({
    mutationFn: api.deleteUser,
    onSuccess: () => {
      refresh()
      toast.success('成员已删除')
    },
    onError: showError,
  })
  return (
    <div className="animate-enter">
      <PageHeader
        title="成员"
        description="管理管理员和编辑者权限"
        actions={
          <Button onClick={() => setCreateOpen(true)}>
            <Plus />
            添加成员
          </Button>
        }
      />
      {users.isLoading ? (
        <Skeleton className="h-80" />
      ) : users.error ? (
        <ErrorView message="当前账号可能没有成员管理权限" retry={() => users.refetch()} />
      ) : !users.data?.length ? (
        <EmptyState icon={Users} title="暂无成员" description="添加团队成员一起管理站点。" />
      ) : (
        <Card>
          <CardContent className="p-0">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="bg-zinc-900 text-[11px] uppercase text-zinc-600">
                  <tr>
                    <th className="px-4 py-3">成员</th>
                    <th className="px-4 py-3">角色</th>
                    <th className="px-4 py-3">状态</th>
                    <th className="px-4 py-3">最近登录</th>
                    <th className="px-4 py-3 text-right">操作</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800">
                  {users.data.map((user) => (
                    <tr key={user.id} className="hover:bg-zinc-900/50">
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-3">
                          <div className="grid size-8 place-items-center rounded-full bg-zinc-800 text-xs font-medium text-zinc-400">
                            {user.display_name.slice(0, 1).toUpperCase()}
                          </div>
                          <div>
                            <p className="font-medium text-zinc-300">{user.display_name}</p>
                            <p className="text-xs text-zinc-600">@{user.username}</p>
                          </div>
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <select
                          aria-label={`修改 ${user.username} 角色`}
                          className="h-8 rounded-lg border border-zinc-700 bg-zinc-900 px-2 text-xs"
                          value={user.role}
                          onChange={(event) =>
                            update.mutate({
                              id: user.id,
                              body: { role: event.target.value as User['role'] },
                            })
                          }
                        >
                          <option value="admin">管理员</option>
                          <option value="editor">编辑者</option>
                        </select>
                      </td>
                      <td className="px-4 py-3">
                        <button
                          onClick={() =>
                            update.mutate({ id: user.id, body: { is_active: !user.is_active } })
                          }
                        >
                          <Badge tone={user.is_active ? 'success' : 'neutral'}>
                            {user.is_active ? '正常' : '停用'}
                          </Badge>
                        </button>
                      </td>
                      <td className="px-4 py-3 text-xs text-zinc-500">
                        {user.last_login_at ? formatDate(user.last_login_at) : '从未登录'}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex justify-end gap-1">
                          <Button size="sm" variant="ghost" onClick={() => setPasswordUser(user)}>
                            <KeyRound />
                            改密
                          </Button>
                          <Button
                            size="icon"
                            variant="ghost"
                            aria-label={`删除 ${user.username}`}
                            onClick={() => remove.mutate(user.id)}
                          >
                            <Trash2 className="text-red-400" />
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
      <CreateUserDialog open={createOpen} onOpenChange={setCreateOpen} onCreated={refresh} />
      <PasswordDialog user={passwordUser} onOpenChange={(open) => !open && setPasswordUser(null)} />
    </div>
  )
}

function CreateUserDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreated: () => void
}) {
  const form = useForm<UserValues>({
    resolver: zodResolver(userSchema),
    defaultValues: { username: '', display_name: '', password: '', role: 'editor' },
  })
  const create = useMutation({
    mutationFn: api.createUser,
    onSuccess: () => {
      onCreated()
      onOpenChange(false)
      form.reset()
      toast.success('成员已添加')
    },
    onError: showError,
  })
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>添加成员</DialogTitle>
          <DialogDescription>创建账号并分配初始角色。</DialogDescription>
        </DialogHeader>
        <form className="space-y-4" onSubmit={form.handleSubmit((values) => create.mutate(values))}>
          <Field>
            <Label htmlFor="user-name">用户名</Label>
            <Input id="user-name" {...form.register('username')} />
            <FieldError>{form.formState.errors.username?.message}</FieldError>
          </Field>
          <Field>
            <Label htmlFor="display-name">显示名称</Label>
            <Input id="display-name" {...form.register('display_name')} />
            <FieldError>{form.formState.errors.display_name?.message}</FieldError>
          </Field>
          <Field>
            <Label htmlFor="user-password">初始密码</Label>
            <Input id="user-password" type="password" {...form.register('password')} />
            <FieldError>{form.formState.errors.password?.message}</FieldError>
          </Field>
          <Field>
            <Label htmlFor="user-role">角色</Label>
            <select
              id="user-role"
              className="h-9 w-full rounded-lg border border-zinc-700 bg-zinc-950 px-3 text-sm"
              {...form.register('role')}
            >
              <option value="editor">编辑者</option>
              <option value="admin">管理员</option>
            </select>
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              取消
            </Button>
            <Button disabled={create.isPending}>
              <UserRound />
              创建成员
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function PasswordDialog({
  user,
  onOpenChange,
}: {
  user: User | null
  onOpenChange: (open: boolean) => void
}) {
  const form = useForm<PasswordValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { password: '', confirm: '' },
  })
  useEffect(() => {
    if (user) form.reset()
  }, [user, form])
  const change = useMutation({
    mutationFn: (password: string) => api.changePassword(user!.id, password),
    onSuccess: () => {
      onOpenChange(false)
      toast.success('密码已更新，旧会话已撤销')
    },
    onError: showError,
  })
  return (
    <Dialog open={Boolean(user)} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>修改 {user?.display_name} 的密码</DialogTitle>
          <DialogDescription>保存后该成员所有现有会话会被撤销。</DialogDescription>
        </DialogHeader>
        <form
          className="space-y-4"
          onSubmit={form.handleSubmit((values) => change.mutate(values.password))}
        >
          <Field>
            <Label htmlFor="new-password">新密码</Label>
            <Input
              id="new-password"
              type="password"
              autoComplete="new-password"
              {...form.register('password')}
            />
            <FieldError>{form.formState.errors.password?.message}</FieldError>
          </Field>
          <Field>
            <Label htmlFor="confirm-password">确认新密码</Label>
            <Input
              id="confirm-password"
              type="password"
              autoComplete="new-password"
              {...form.register('confirm')}
            />
            <FieldError>{form.formState.errors.confirm?.message}</FieldError>
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
              取消
            </Button>
            <Button disabled={change.isPending}>
              <Shield />
              更新密码
            </Button>
          </div>
        </form>
      </DialogContent>
    </Dialog>
  )
}

function showError(error: Error) {
  toast.error(error instanceof ApiError ? error.message : '操作失败')
}
