import {
  Activity,
  Archive,
  ChevronRight,
  Command,
  FileUp,
  Home,
  LogOut,
  Settings,
  Users,
  Webhook,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { useMutation, useQueryClient } from '@tanstack/react-query'

import { api } from '@/lib/api'
import { cn } from '@/lib/utils'
import { Button } from '@/components/ui/button'
import { CommandPalette } from './command-palette'

const navigation = [
  { label: '概览', path: '/', icon: Home, exact: true },
  { label: '站点', path: '/sites', icon: Webhook },
  { label: '发布', path: '/publish', icon: FileUp },
  { label: '回收站', path: '/recycle', icon: Archive },
  { label: '成员', path: '/users', icon: Users },
  { label: '审计', path: '/audit', icon: Activity },
]

const names: Record<string, string> = {
  sites: '站点',
  publish: '发布',
  recycle: '回收站',
  users: '成员',
  audit: '审计日志',
  profile: '个人设置',
}

export function AppShell() {
  const [commandOpen, setCommandOpen] = useState(false)
  const location = useLocation()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const logout = useMutation({
    mutationFn: api.logout,
    onSettled: () => {
      queryClient.clear()
      navigate('/login')
    },
  })
  useEffect(() => {
    function shortcut(event: KeyboardEvent) {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setCommandOpen(true)
      }
    }
    window.addEventListener('keydown', shortcut)
    return () => window.removeEventListener('keydown', shortcut)
  }, [])
  const parts = location.pathname.split('/').filter(Boolean)
  return (
    <div className="min-h-screen bg-transparent text-zinc-100">
      <aside className="fixed inset-y-0 left-0 z-40 hidden w-60 border-r border-zinc-800/80 bg-zinc-950/95 backdrop-blur md:flex md:flex-col">
        <Link to="/" className="flex h-16 items-center gap-3 border-b border-zinc-800 px-5">
          <div className="grid size-8 place-items-center rounded-lg bg-violet-500 font-bold text-white shadow-lg shadow-violet-500/20">
            A
          </div>
          <div>
            <p className="text-sm font-semibold tracking-wide">Atlas</p>
            <p className="text-[11px] text-zinc-600">静态站点控制台</p>
          </div>
        </Link>
        <nav className="flex-1 space-y-1 p-3" aria-label="主导航">
          {navigation.map((item) => (
            <NavLink
              key={item.path}
              to={item.path}
              end={item.exact}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
                  isActive
                    ? 'bg-violet-500/12 text-violet-200'
                    : 'text-zinc-500 hover:bg-zinc-900 hover:text-zinc-200',
                )
              }
            >
              <item.icon className="size-4" />
              {item.label}
            </NavLink>
          ))}
        </nav>
        <div className="space-y-1 border-t border-zinc-800 p-3">
          <NavLink
            to="/profile"
            className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-zinc-500 hover:bg-zinc-900 hover:text-zinc-200"
          >
            <Settings className="size-4" />
            个人设置
          </NavLink>
          <button
            onClick={() => logout.mutate()}
            className="flex w-full items-center gap-3 rounded-lg px-3 py-2 text-sm text-zinc-500 hover:bg-zinc-900 hover:text-zinc-200"
          >
            <LogOut className="size-4" />
            退出登录
          </button>
        </div>
      </aside>
      <div className="md:pl-60">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between border-b border-zinc-800/80 bg-zinc-950/75 px-4 backdrop-blur-xl sm:px-6">
          <div className="flex items-center gap-2 text-sm text-zinc-600">
            <Link to="/" className="hover:text-zinc-300">
              Atlas
            </Link>
            {parts.map((part, index) => (
              <span key={`${part}-${index}`} className="flex items-center gap-2">
                <ChevronRight className="size-3" />
                <span className={index === parts.length - 1 ? 'text-zinc-300' : ''}>
                  {names[part] ?? part}
                </span>
              </span>
            ))}
          </div>
          <Button
            variant="outline"
            className="w-44 justify-between text-zinc-500"
            onClick={() => setCommandOpen(true)}
          >
            <span className="flex items-center gap-2">
              <Command />
              快速操作
            </span>
            <kbd className="text-[10px]">⌘K</kbd>
          </Button>
        </header>
        <main className="mx-auto max-w-[1500px] p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
      <CommandPalette open={commandOpen} onOpenChange={setCommandOpen} />
    </div>
  )
}
